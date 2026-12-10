"""Executa uma unica busca GET no X, sem webhook e sem alterar as filas."""

import json
from pathlib import Path

import httpx
from dotenv import dotenv_values


def main():
    config = dotenv_values(Path(__file__).with_name('.env'))
    token = (config.get('X_BEARER_TOKEN') or '').strip()
    if not token:
        print('Preencha X_BEARER_TOKEN no .env com o Bearer Token, nao a API Key.')
        return 1
    query = config.get('X_QUERY') or '#suafesta -is:retweet -is:reply'
    try:
        response = httpx.get(
            'https://api.x.com/2/tweets/search/recent',
            params={'query': query, 'max_results': 10},
            headers={'Authorization': f'Bearer {token}'},
            timeout=20,
        )
    except httpx.RequestError:
        print('Falha de conexao com o X; nao foi possivel validar o token.')
        return 1
    print(f'HTTP {response.status_code}')
    try:
        data = response.json()
    except ValueError:
        print('O X retornou uma resposta que nao e JSON.')
        return 1
    if response.status_code == 200 and not data.get('errors'):
        print(f'Consulta realizada. Posts encontrados: {len(data.get("data", []))}.')
        print('Zero posts tambem e um resultado valido: o GET funcionou.')
        return 0
    details = {key: data[key] for key in ('title', 'detail', 'errors', 'type') if key in data}
    print(json.dumps(details, ensure_ascii=True).replace(token, '[TOKEN OCULTO]'))
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
