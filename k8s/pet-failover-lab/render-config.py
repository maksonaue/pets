import ipaddress
import json
import pathlib
import sys

base = pathlib.Path(__file__).resolve().parent
dns = str(ipaddress.IPv4Address(sys.argv[1]))
config = (base / 'nginx.conf').read_text(encoding='utf-8').replace('__CLUSTER_DNS__', dns)
html = {target: (base / source).read_text(encoding='utf-8') for target, source in {
    'index.html': 'index.html', 'frontend.css': 'frontend.css',
    'frontend.js': 'frontend.js', 'unavailable.html': 'unavailable.html'
}.items()}
items = []
for name, data in [('pet-frontend-html', html), ('pet-frontend-nginx', {'default.conf': config})]:
    items.append({'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {'name': name, 'namespace': 'default'}, 'data': data})
(base / 'generated-config.json').write_text(json.dumps({'apiVersion': 'v1', 'kind': 'List', 'items': items}, ensure_ascii=False, indent=2), encoding='utf-8')
