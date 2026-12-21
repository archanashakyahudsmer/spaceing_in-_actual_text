from __future__ import annotations

from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, NameObject,
    NumberObject, TextStringObject, ByteStringObject, create_string_object,
)


def dereference(obj: Any) -> Any:
    try:
        return obj.get_object()
    except Exception:
        return obj


def indirect_key(obj: Any):
    if hasattr(obj, "idnum") and hasattr(obj, "generation"):
        return int(obj.idnum), int(obj.generation)
    ref = getattr(obj, "indirect_reference", None)
    if ref is not None:
        return int(ref.idnum), int(ref.generation)
    return None


def build_page_reference_map(reader: PdfReader):
    result = {}
    for page_index, page in enumerate(reader.pages):
        ref = getattr(page, "indirect_reference", None)
        if ref is not None:
            result[(int(ref.idnum), int(ref.generation))] = page_index + 1
    return result


def resolve_page_number(page_obj, inherited_page, page_ref_map):
    if page_obj is None:
        return inherited_page
    key = indirect_key(page_obj)
    if key is not None and key in page_ref_map:
        return page_ref_map[key]
    resolved = dereference(page_obj)
    key = indirect_key(resolved)
    if key is not None and key in page_ref_map:
        return page_ref_map[key]
    return inherited_page


def mcids_from_k_value(k_value):
    found = []
    if isinstance(k_value, (list, ArrayObject)):
        for child in k_value:
            found.extend(mcids_from_k_value(child))
        return found
    resolved = dereference(k_value)
    if isinstance(resolved, (int, NumberObject)) and not isinstance(resolved, bool):
        return [int(resolved)]
    if hasattr(resolved, "get"):
        value = resolved.get("/MCID")
        if value is not None:
            try:
                found.append(int(value))
            except (TypeError, ValueError):
                pass
    return found


def decode_pdf_actual_text(value: Any) -> str:
    """Decode /ActualText while preserving internal characters.

    Terminal NUL bytes in malformed ByteStringObject values are treated as
    string terminators. The original object type is audited separately and
    such values are rewritten as proper PDF TextStringObject instances.
    """
    if value is None:
        return ""
    if isinstance(value, TextStringObject):
        return str(value)
    if isinstance(value, (bytes, bytearray, ByteStringObject)):
        raw = bytes(value)
        logical_raw = raw.rstrip(b"\x00")
        decoded = create_string_object(logical_raw)
        if isinstance(decoded, TextStringObject):
            return str(decoded)
        return logical_raw.decode("latin-1")
    if isinstance(value, str):
        return str(value)
    return str(value)


def iter_span_structure_elements(reader_or_writer):
    """Yield /Span elements reachable from the PDF accessibility tag tree only."""
    if hasattr(reader_or_writer, "_root_object"):  # PdfWriter
        root = reader_or_writer._root_object
    else:  # PdfReader
        root = reader_or_writer.trailer["/Root"]
    struct_root = dereference(root.get("/StructTreeRoot"))
    if not hasattr(struct_root, "get"):
        raise ValueError("The PDF does not contain a readable tag tree.")

    page_ref_map = build_page_reference_map(reader_or_writer)
    visited = set()
    span_index = 0

    def walk(node, inherited_page=None):
        nonlocal span_index
        if isinstance(node, (list, ArrayObject)):
            for child in node:
                yield from walk(child, inherited_page)
            return

        obj = dereference(node)
        if not hasattr(obj, "get") or obj.get("/S") is None or obj.get("/K") is None:
            return

        key = indirect_key(node)
        marker = ("indirect", key) if key is not None else ("direct", id(obj))
        if marker in visited:
            return
        visited.add(marker)

        page_number = resolve_page_number(obj.get("/Pg"), inherited_page, page_ref_map)
        if str(obj.get("/S")) == "/Span":
            span_index += 1
            raw_actual = obj.get("/ActualText")
            yield {
                "span_index": span_index,
                "object": obj,
                "page": page_number,
                "mcids": sorted(set(mcids_from_k_value(obj.get("/K")))),
                "has_actualtext": "/ActualText" in obj,
                "raw_actualtext": raw_actual,
                "raw_actualtext_type": type(raw_actual).__name__ if raw_actual is not None else None,
                "requires_text_string_rewrite": isinstance(raw_actual, ByteStringObject),
                "actualtext": decode_pdf_actual_text(raw_actual) if raw_actual is not None else None,
            }

        # Only descend through the tag tree's /K children.
        yield from walk(obj.get("/K"), page_number)

    yield from walk(struct_root.get("/K"))


def normalize_span_boundaries(text: str) -> str:
    """Remove all boundary whitespace, then add exactly one ASCII space at each end.

    Whitespace between the first and last non-whitespace characters is preserved
    byte-for-character; internal spacing is never collapsed or rewritten.
    """
    if text is None or text == "":
        return text
    body = text.strip()
    if body == "":
        return text
    return " " + body + " "


def normalize_pdf(input_path: Path, output_path: Path):
    """Normalize /ActualText on every /Span StructElem, not MCID-derived subsets."""
    input_path = Path(input_path)
    output_path = Path(output_path)
    if not input_path.is_file():
        raise FileNotFoundError("Input PDF does not exist.")
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Choose a different output file; the source is never overwritten.")

    reader = PdfReader(str(input_path), strict=False)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported. Remove the password first.")
    if reader.trailer["/Root"].get("/StructTreeRoot") is None:
        raise ValueError("This PDF does not contain a tagged-PDF structure tree.")

    source_records = list(iter_span_structure_elements(reader))
    if not source_records:
        raise ValueError("No /Span structure elements were found in the structure tree.")

    # Build expected results from each Span's own /ActualText property only.
    expected = []
    changes = []
    missing_actualtext = 0
    empty_actualtext = 0
    already_compliant = 0
    unreadable_actualtext = 0

    for index, record in enumerate(source_records, start=1):
        before = record["actualtext"]
        status = "present"
        after = before
        if not record["has_actualtext"] or before is None:
            status = "missing_property"
            missing_actualtext += 1
        elif before == "":
            status = "empty"
            empty_actualtext += 1
        elif not before.strip():
            status = "whitespace_only"
            empty_actualtext += 1
        else:
            try:
                after = normalize_span_boundaries(before)
            except Exception:
                status = "unreadable"
                unreadable_actualtext += 1
                after = before
            else:
                if after == before and not record["requires_text_string_rewrite"]:
                    status = "already_compliant"
                    already_compliant += 1
                else:
                    # Re-encode malformed byte strings even if the decoded
                    # boundary spacing is already compliant.
                    status = "reencoded" if after == before else "updated"
                    changes.append({
                        "span_index": index,
                        "page": record["page"],
                        "mcids": record["mcids"],
                        "before": before,
                        "after": after,
                        "reason": (
                            "Re-encoded malformed PDF byte string as TextStringObject"
                            if status == "reencoded"
                            else "Normalized leading and trailing whitespace"
                        ),
                        "original_pdf_string_type": record["raw_actualtext_type"],
                    })
        expected.append({
            "span_index": index,
            "page": record["page"],
            "mcids": record["mcids"],
            "has_actualtext": record["has_actualtext"],
            "before": before,
            "after": after,
            "status": status,
        })

    # Update by tag-tree order. MCIDs can be duplicated or absent, so they
    # must never be used as the identity of a Span structure element.
    writer = PdfWriter(clone_from=reader)
    writer_records = list(iter_span_structure_elements(writer))
    if len(writer_records) != len(expected):
        raise RuntimeError(
            "Tag-tree coverage changed while cloning the PDF: "
            f"source has {len(expected)} Span elements, clone has {len(writer_records)}."
        )

    for item, record in zip(expected, writer_records):
        if item["status"] in {"updated", "reencoded"}:
            record["object"][NameObject("/ActualText")] = TextStringObject(item["after"])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as handle:
        writer.write(handle)

    # Reopen and verify the tag tree only, in its own traversal order.
    output_reader = PdfReader(str(output_path), strict=False)
    output_records = list(iter_span_structure_elements(output_reader))
    if len(output_records) != len(expected):
        raise RuntimeError(
            "Saved tag-tree verification failed: expected "
            f"{len(expected)} Span elements but found {len(output_records)}."
        )

    verification_failures = []
    for item, record in zip(expected, output_records):
        if item["status"] in {"updated", "reencoded"}:
            actual_after = record["actualtext"]
            if (
                actual_after != item["after"]
                or isinstance(record["raw_actualtext"], ByteStringObject)
                or not isinstance(record["raw_actualtext"], TextStringObject)
            ):
                verification_failures.append({
                    "span_index": item["span_index"],
                    "page": item["page"],
                    "mcids": item["mcids"],
                    "expected": item["after"],
                    "found": actual_after,
                    "saved_pdf_string_type": type(record["raw_actualtext"]).__name__,
                })
        elif item["status"] in {"missing_property", "empty", "whitespace_only", "unreadable"}:
            if (
                record["has_actualtext"] != item["has_actualtext"]
                or record["actualtext"] != item["before"]
            ):
                verification_failures.append({
                    "span_index": item["span_index"],
                    "page": item["page"],
                    "reason": "A skipped ActualText property unexpectedly changed.",
                })
        elif record["actualtext"] != item["before"]:
            verification_failures.append({
                "span_index": item["span_index"],
                "page": item["page"],
                "reason": "An already-compliant ActualText value unexpectedly changed.",
            })

    if verification_failures:
        raise RuntimeError(
            "Saved PDF verification failed for "
            f"{len(verification_failures)} Span element(s): {verification_failures[:8]}"
        )

    return {
        "pages": len(reader.pages),
        "span_elements": len(source_records),
        "span_mcids": sum(len(record["mcids"]) for record in source_records),
        "updated": sum(1 for item in expected if item["status"] == "updated"),
        "reencoded": sum(1 for item in expected if item["status"] == "reencoded"),
        "already_compliant": already_compliant,
        "empty_or_unreadable": empty_actualtext + unreadable_actualtext,
        "empty_actualtext": empty_actualtext,
        "missing_actualtext": missing_actualtext,
        "unreadable_actualtext": unreadable_actualtext,
        "verification_failures": len(verification_failures),
        "changes": changes,
        "audit": expected,
        "output_bytes": output_path.stat().st_size,
    }

