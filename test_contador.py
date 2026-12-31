import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as service
import contador


class ContadorTests(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for nome, valor in (
            ('relogio', contador.Relogio()),
            ('MARCA_NO_TELAO', Path(pasta.name) / 'marca'),
        ):
            patcher = patch.object(contador, nome, valor)
            patcher.start()
            self.addCleanup(patcher.stop)
        contador.relogio.proxima = float('inf')

    def test_alvo_is_midnight_in_teresina(self):
        with patch.dict(os.environ, {'VIRADA_ALVO': ''}):
            # 1 jan 2027 03:00 UTC.
            self.assertEqual(contador.alvo().timestamp(), 1798772400)
        with patch.dict(os.environ, {'VIRADA_ALVO': '2027-01-01T00:00:00'}):
            self.assertRaises(ValueError, contador.alvo)

    def test_official_time_ignores_wrong_computer_clock(self):
        verdade = time.time()
        contador.relogio.base = verdade - time.perf_counter()
        with patch.object(contador.time, 'time', return_value=verdade - 300):
            self.assertAlmostEqual(contador.relogio.agora(), verdade, delta=0.5)

    def test_ntp_reply_is_decoded_and_failures_fall_back(self):
        class Conexao:
            def __init__(self, resposta):
                self.resposta = resposta

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            settimeout = connect = send = lambda self, *_: None

            def recv(self, _):
                return self.resposta

        s = 1798772400 + contador.SEGUNDOS_1900_A_1970
        boa = b'\x24\x01' + 30 * b'\0' + struct.pack('!4I', s, 2**31, s, 2**31)
        with patch.object(contador.socket, 'socket', return_value=Conexao(boa)):
            self.assertTrue(contador.relogio.sincronizar())
        self.assertAlmostEqual(contador.relogio.agora(), 1798772400.5, delta=0.2)
        base = contador.relogio.base
        ruim = b'\xe4\x00' + 46 * b'\0'
        with patch.object(contador.socket, 'socket', return_value=Conexao(ruim)):
            self.assertFalse(contador.relogio.sincronizar())
        self.assertEqual(contador.relogio.base, base)

    def test_panel_shows_and_hides_on_the_projection(self):
        with patch.dict(os.environ, {'APP_MODE': 'demo'}), TestClient(service.app) as client:
            self.assertEqual(client.get('/contador').status_code, 200)
            estado = client.get('/contador/estado').json()
            self.assertFalse(estado['ativo'])
            self.assertFalse(estado['hora_oficial'])
            self.assertEqual(estado['ano'], 2027)
            self.assertTrue(client.post('/contador', json={'ativo': True}).json()['ativo'])
        with patch.dict(os.environ, {'APP_MODE': 'demo'}), TestClient(service.app) as client:
            self.assertTrue(client.get('/contador/estado').json()['ativo'])
            self.assertFalse(client.post('/contador', json={'ativo': False}).json()['ativo'])


if __name__ == '__main__':
    unittest.main()
