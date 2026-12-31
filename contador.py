"""Contador da virada do ano: hora oficial, tela de projeção e controle pelo painel."""

import os
import socket
import struct
import threading
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel

ALVO_PADRAO = '2027-01-01T00:00:00-03:00'
SERVIDORES_NTP = ('a.st1.ntp.br', 'b.st1.ntp.br', 'time.google.com')
SEGUNDOS_1900_A_1970 = 2208988800
RENOVAR_A_CADA = 600
TENTAR_DE_NOVO_EM = 15

router = APIRouter(prefix='/contador', tags=['Contador da virada'])
# Em arquivo, para um reinício do app perto da meia-noite não tirar o contador do telão.
MARCA_NO_TELAO = Path(__file__).with_name('.contador-no-telao')


def consultar_ntp(servidor, timeout=2):
    """Devolve a hora oficial menos o relógio monotônico deste processo, em segundos."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexao:
        conexao.settimeout(timeout)
        conexao.connect((servidor, 123))
        envio = time.perf_counter()
        conexao.send(b'\x23' + 47 * b'\0')
        pacote = conexao.recv(512)
        chegada = time.perf_counter()
    if len(pacote) < 48 or pacote[0] >> 6 == 3 or not 1 <= pacote[1] <= 15:
        raise ValueError('Resposta NTP inválida.')
    recebido, fracao_r, enviado, fracao_e = struct.unpack('!4I', pacote[32:48])
    meio = (recebido + enviado) / 2 + (fracao_r + fracao_e) / 2**33 - SEGUNDOS_1900_A_1970
    return meio - (envio + chegada) / 2


class Relogio:
    """Hora oficial que não depende do relógio do computador, nem de ele ser corrigido depois."""

    def __init__(self):
        self.base = None
        self.proxima = 0.0
        self.trava = threading.Lock()

    def agora(self):
        if self.base is None:
            return time.time()
        return self.base + time.perf_counter()

    def sincronizar(self):
        for servidor in SERVIDORES_NTP:
            try:
                self.base = consultar_ntp(servidor)
                return True
            except (OSError, ValueError):
                continue
        return False

    def renovar(self):
        """Sincroniza em segundo plano; sem rede, continua com a última hora oficial obtida."""
        with self.trava:
            if time.perf_counter() < self.proxima:
                return
            self.proxima = time.perf_counter() + (TENTAR_DE_NOVO_EM + 6)

        def tarefa():
            if self.sincronizar():
                self.proxima = time.perf_counter() + RENOVAR_A_CADA

        threading.Thread(target=tarefa, daemon=True).start()


relogio = Relogio()


def alvo():
    data = datetime.fromisoformat(os.getenv('VIRADA_ALVO') or ALVO_PADRAO)
    if data.tzinfo is None:
        raise ValueError('VIRADA_ALVO precisa do fuso, por exemplo 2027-01-01T00:00:00-03:00.')
    return data


class ContadorEscolha(BaseModel):
    ativo: bool


def estado():
    relogio.renovar()
    data = alvo()
    return {
        'ativo': MARCA_NO_TELAO.exists(),
        'agora': relogio.agora() * 1000,
        'alvo': data.timestamp() * 1000,
        'ano': data.year,
        'hora_oficial': relogio.base is not None,
    }


@router.get('', include_in_schema=False)
async def pagina():
    return FileResponse(Path(__file__).with_name('static') / 'contador.html')


@router.get('/estado')
async def ver_estado():
    return estado()


@router.post('')
async def mostrar_no_telao(escolha: ContadorEscolha):
    if escolha.ativo:
        MARCA_NO_TELAO.touch()
    else:
        MARCA_NO_TELAO.unlink(missing_ok=True)
    return estado()
