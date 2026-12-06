"""miband-ponte: protocolo Zepp OS da Mi Band 7 em Python puro.

Cada módulo cuida de uma camada, de baixo para cima:

- ``ecdh_b163``: troca de chaves da autenticação (curva NIST B-163)
- ``cripto``: AES-128-ECB sem padding e CRC32
- ``chunks``: divisão das mensagens em pedaços, com criptografia opcional
- ``autenticacao``: conversa de autenticação no endpoint 0x0082
- ``mensagens_app``: mensagens com apps da pulseira no endpoint 0x00a0

Nada aqui fala Bluetooth ainda: são só bytes, conferidos contra o Java
original do Gadgetbridge (veja ``tests/`` e ``ferramentas/referencia-java``).
"""
