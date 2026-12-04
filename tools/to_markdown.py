def pdf_to_markdown(percorso) -> str | None:
    """
    Converte un PDF in Markdown.
    Priorità: docling → pypdf → None.
    """
    # 1. Prova docling
    try:
        from docling.document_converter import DocumentConverter
    except ImportError:
        pass
    else:
        converter = DocumentConverter()
        return converter.convert(str(percorso)).document.export_to_markdown()

    # 2. Prova pypdf
    try:
        import pypdf
    except ImportError:
        return None

    reader = pypdf.PdfReader(str(percorso))
    testi = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(testi)
