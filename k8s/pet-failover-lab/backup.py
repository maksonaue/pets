import json
import pathlib
import sys

directory = pathlib.Path(sys.argv[1])
for name in ('backend', 'service'):
    original = json.loads((directory / (name + '-raw.json')).read_text())
    metadata = {k: original['metadata'][k] for k in ('name', 'namespace', 'labels', 'annotations') if k in original['metadata']}
    metadata.get('annotations', {}).pop('kubectl.kubernetes.io/last-applied-configuration', None)
    clean = {k: original[k] for k in ('apiVersion', 'kind', 'spec')}
    clean['metadata'] = metadata
    (directory / (name + '.json')).write_text(json.dumps(clean, indent=2), encoding='utf-8')
    (directory / (name + '-restore-patch.json')).write_text(json.dumps([
        {'op': 'replace', 'path': '/spec', 'value': original['spec']}
    ], indent=2), encoding='utf-8')
