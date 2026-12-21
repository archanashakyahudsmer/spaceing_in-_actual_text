# Span Space Normalizer

A local Windows application that normalizes only the `/ActualText` property
of `/Span` tags in a PDF accessibility structure tree.

## Exact rule

For each `/Span` tag with non-empty `/ActualText`:

1. Remove all leading and trailing whitespace.
2. Add exactly one ordinary ASCII space at the beginning and end.
3. Preserve all internal characters and whitespace.

Empty or whitespace-only ActualText is left unchanged. Missing ActualText is
reported and is never filled from visible page text.

## Scope

The processor starts at `/StructTreeRoot` and follows nested structure-element
`/K` children. It processes every `/Span` reachable in the accessibility tag
tree, including nested tags. It does not inspect page content streams, visible
text, figures, images, OCR, layout, or reading order.

Each Span is matched between the source, cloned PDF, and saved PDF by its
position in tag-tree traversal order, not by MCID. MCIDs can be duplicated or
absent and are metadata only in this application.

Malformed PDF byte-string ActualText values are rewritten as proper PDF
TextStringObject values. The output is reopened and the complete tag tree is
traversed again to verify every Span.

## Run on Windows

1. Install Python 3.10 or newer.
2. Double-click `run_local.bat`, or run:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python launcher.py
```

The local browser opens at `http://127.0.0.1:8765`.

## Build the Windows executable

Run `build_exe.bat` on Windows. The build creates
`dist\SpanSpaceNormalizer\SpanSpaceNormalizer.exe`.
Distribute the complete `dist\SpanSpaceNormalizer` folder.

## API

`POST /api/normalize-span-spaces`

Multipart upload field: `file`. The response body is the normalized PDF.
