"""Server-side document interpretation package.

Submodules:
- ``ocr``: text layer / Tesseract OCR with honest "needs manual" failures
- ``groq_client``: the only place the AI provider is called
- ``safety``: prompt-injection guard + deterministic checks
- ``fallback``: regex extractor used when no AI is configured
- ``pipeline``: the end-to-end interpretation that persists versions
"""
