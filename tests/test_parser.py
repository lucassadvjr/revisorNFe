

def test_encoding_desconhecido_vira_xml_invalido(tmp_path):
    import pytest
    from revisor_fiscal.parser import XMLInvalido, ler_nfe
    arquivo = tmp_path / "x.xml"
    arquivo.write_bytes(b'<?xml version="1.0" encoding="foo"?><NFe/>')
    with pytest.raises(XMLInvalido):
        ler_nfe(arquivo)
