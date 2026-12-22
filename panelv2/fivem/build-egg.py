"""Builds panelv2/egg-fivem.json's install script and settings from this folder:
skynode-deploy.py is embedded in the install script. Run after changing it:
python panelv2/fivem/build-egg.py"""
import json, os, re

here = os.path.dirname(os.path.abspath(__file__))
egg_path = os.path.join(here, '..', 'egg-fivem.json')
egg = json.load(open(egg_path, encoding='utf-8'))
deploy = open(os.path.join(here, 'skynode-deploy.py'), encoding='utf-8').read()
assert 'SKYNODE_PY' not in deploy
sync = open(os.path.join(here, 'license-sync.sh'), encoding='utf-8').read()
assert 'SKYNODE_SH' not in sync

script = egg['scripts']['installation']['script'].replace('\r\n', '\n')
script = script.split('\n# Skynode: deploy the server type')[0].rstrip('\n')
script = script.replace('echo "install complete"', '').rstrip('\n')
script += '''

# Skynode: deploy the server type (a txAdmin recipe: CFX Default, ESX, QBCore, ...), write txAdmin's
# settings and its owner login, so the server starts ready without txAdmin's setup wizard.
# Source: skynodehost/eggs panelv2/fivem/skynode-deploy.py
if [ "${TXADMIN_ENABLE}" == "1" ]; then
  apt install -y python3 python3-yaml python3-pymysql python3-bcrypt
  cat > /tmp/skynode-deploy.py <<'SKYNODE_PY'
''' + deploy + '''SKYNODE_PY
  SN_ROOT=/mnt/server python3 /tmp/skynode-deploy.py || exit 1
  # Copies a key set on the Startup page into txAdmin's server.cfg at every start (see startup).
  mkdir -p /mnt/server/.skynode
  cat > /mnt/server/.skynode/license-sync.sh <<'SKYNODE_SH'
''' + sync + '''SKYNODE_SH
fi

echo "install complete"
'''
egg['scripts']['installation']['script'] = script

startup = egg['startup']
sync_cmd = '[ -f .skynode/license-sync.sh ] && sh .skynode/license-sync.sh; '
prefix = sync_cmd + 'TXHOST_FXS_PORT=${SERVER_PORT} TXHOST_MAX_SLOTS={{MAX_PLAYERS}} TXHOST_PROVIDER_NAME=Skynode '
startup = startup.replace(sync_cmd, '')
startup = re.sub(r'^TXHOST_FXS_PORT=\S+ TXHOST_MAX_SLOTS=\S+ TXHOST_PROVIDER_NAME=\S+ ', '', startup)
egg['startup'] = prefix + startup

def var(env, name, desc, default, viewable, editable, rules):
    return {'name': name, 'description': desc, 'env_variable': env, 'default_value': default,
            'user_viewable': viewable, 'user_editable': editable, 'rules': rules, 'field_type': 'text'}

new = [
    var('FRAMEWORK', 'Server type', 'What the install sets up: cfx (CFX Default), esx (ESX Legacy), qbcore, qbox or vmenu. Change it on the panel\'s txAdmin page, which also makes the database.', 'cfx', True, False, 'required|string|in:cfx,esx,qbcore,qbox,vmenu'),
    var('SN_DB_HOST', 'Database host', 'Set by the panel when the server type needs a database.', '', False, False, 'nullable|string|max:191'),
    var('SN_DB_PORT', 'Database port', 'Set by the panel.', '3306', False, False, 'nullable|integer'),
    var('SN_DB_USER', 'Database user', 'Set by the panel.', '', False, False, 'nullable|string|max:191'),
    var('SN_DB_PASS', 'Database password', 'Set by the panel.', '', False, False, 'nullable|string|max:191'),
    var('SN_DB_NAME', 'Database name', 'Set by the panel.', '', False, False, 'nullable|string|max:191'),
    var('SN_DB_RESET', 'Empty the database on install', 'Set by the panel when switching server type: 1 empties the database first.', '0', False, False, 'nullable|in:0,1'),
]
have = {v['env_variable'] for v in egg['variables']}
egg['variables'] += [v for v in new if v['env_variable'] not in have]
for v in egg['variables']:
    if v['env_variable'] == 'FIVEM_LICENSE':
        v['description'] = 'Your server license key from portal.cfx.re (cfxk_...). Used from the next start: saving it on the panel\'s txAdmin page restarts the server straight away.'
        v['rules'] = 'required|string|max:64'

egg['description'] = re.sub(r'\s*Skynode:.*$', '', egg.get('description') or '', flags=re.S) + (
    "\n\nSkynode: every new server is set up automatically (CFX Default, with txAdmin's owner login). "
    "Customers switch to ESX, QBCore or Qbox on the panel's txAdmin page, which makes the database.")
json.dump(egg, open(egg_path, 'w', encoding='utf-8', newline='\n'), indent=4, ensure_ascii=False)
open(egg_path, 'a', encoding='utf-8', newline='\n').write('\n')
print('built', len(script), 'bytes of install script')
