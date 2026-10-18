"""Diagnostico limitado: uma pagina de busca e um lote de verificacao, sem webhook."""
import json
import os
import httpx
import app


def report(label, response):
    print(label, 'HTTP', response.status_code)
    try:
        data = response.json()
    except ValueError:
        print('Resposta nao JSON')
        return {}
    summary = {'posts': len(data.get('data') or []),
               'errors': data.get('errors'), 'title': data.get('title'),
               'detail': data.get('detail')}
    print(json.dumps(summary, ensure_ascii=True).replace(os.getenv('X_BEARER_TOKEN') or '__NO_TOKEN__', '[OCULTO]'))
    return data


def main():
    headers = {'Authorization': 'Bearer ' + os.environ['X_BEARER_TOKEN']}
    params = {'query': os.getenv('X_QUERY'), 'max_results': 100, 'sort_order': 'recency',
              'tweet.fields': 'author_id,created_at,entities,public_metrics,attachments',
              'expansions': 'author_id,attachments.media_keys',
              'user.fields': 'name,username,profile_image_url',
              'media.fields': 'type,url,preview_image_url,alt_text,width,height'}
    try:
        with httpx.Client(timeout=20) as client:
            data = report('BUSCA', client.get('https://api.x.com/2/tweets/search/recent', params=params, headers=headers))
            ids = [p['id'] for p in data.get('data', [])]
            if ids:
                report('VERIFICACAO', client.get('https://api.x.com/2/tweets', params={'ids': ','.join(ids)}, headers=headers))
    except httpx.RequestError as exc:
        print(app.descrever_falha(exc, 'Diagnostico'))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
