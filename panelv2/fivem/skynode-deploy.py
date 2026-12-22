#!/usr/bin/env python3
"""
Skynode FiveM/RedM deployer: runs a txAdmin recipe during the egg's install, so a new server
starts ready to play, without txAdmin's setup wizard.

It does what txAdmin's own deployer does (same tasks, same variables, same server.cfg
template), then writes txAdmin's settings (txData/default/config.json) to point at the deployed
folder, and makes txAdmin's owner login with a one-time password.

The egg's install script embeds this file. Settings come from the server's variables:
  FRAMEWORK       cfx (default), esx, qbcore, qbox, vmenu, redm, vorp
  SERVER_HOSTNAME, MAX_PLAYERS, FIVEM_LICENSE, SERVER_PORT
  SN_DB_HOST, SN_DB_PORT, SN_DB_USER, SN_DB_PASS, SN_DB_NAME   set by the panel for frameworks
                  that need a database
  SN_DB_RESET     1: empty the database before deploying (the panel asks the customer first)

Deploys again only when FRAMEWORK changed, or the deployed folder is gone. A folder of the same
name is kept, renamed with the date, never deleted.
"""

import io
import json
import os
import re
import secrets
import shutil
import string
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timezone

ROOT = os.environ.get('SN_ROOT', '/mnt/server')
CONTAINER = '/home/container'
TXDATA = os.path.join(ROOT, 'txData')
STATE = os.path.join(ROOT, '.skynode', 'fivem.json')
LOGIN = os.path.join(ROOT, '.skynode', 'txadmin-login.json')

RAW = 'https://raw.githubusercontent.com'
RECIPES = {
    'cfx': ('CFXDefault', f'{RAW}/citizenfx/txAdmin-recipes/refs/heads/main/default-fivem/recipe.yaml'),
    'esx': ('ESXLegacy', f'{RAW}/esx-framework/ESX-recipes/legacy/recipe.yaml'),
    'qbcore': ('QBCore', f'{RAW}/qbcore-framework/txAdminRecipe/main/qbcore.yaml'),
    'qbox': ('Qbox', f'{RAW}/Qbox-project/txAdminRecipe/refs/heads/main/qbox.yaml'),
    'vmenu': ('vMenu', 'https://github.com/TomGrobbe/vMenu/releases/latest/download/txadmin-vmenu-legacy-recipe.yaml'),
    'redm': ('RedMDefault', f'{RAW}/citizenfx/txAdmin-recipes/refs/heads/main/default-redm/recipe.yaml'),
    'vorp': ('VORPCore', f'{RAW}/VORPCORE/VORP_txAdmin/main/vorp_recipe.yaml'),
}

UA = {'User-Agent': 'skynode-deployer/1.0'}


def log(msg):
    print(f'[skynode] {msg}', flush=True)


def fail(msg):
    print(f'[skynode] ERROR: {msg}', flush=True)
    sys.exit(1)


def fetch(url, tries=5):
    last = None
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - retried, then reported
            last = e
            log(f'download failed ({attempt}/{tries}): {url}: {e}')
            time.sleep(min(30, 3 * attempt))
    raise RuntimeError(f'could not download {url}: {last}')


def safe_path(base, rel):
    """A recipe path inside the deploy folder, never outside it (same rule as txAdmin)."""
    target = os.path.realpath(os.path.join(base, rel))
    root = os.path.realpath(base)
    if target != root and not target.startswith(root + os.sep):
        raise RuntimeError(f'path leaves the deploy folder: {rel}')
    return target


def replace_vars(text, ctx):
    for key, value in ctx.items():
        if key.startswith('$') or value is None or key == 'dbConnection':
            continue
        text = text.replace('{{' + key + '}}', str(value).lower() if isinstance(value, bool) else str(value))
    return text


GITHUB = re.compile(r'^((https?://github\.com/)?|@)?([\w.\-_]+)/([\w.\-_]+).*')


def extract_zip(data, dest, subpath=''):
    """Extract a zip into dest. With subpath, only that folder inside the zip's top folder."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        prefix = ''
        if subpath is not None and names and names[0].endswith('/'):
            prefix = names[0] + (subpath.strip('/') + '/' if subpath else '')
        os.makedirs(dest, exist_ok=True)
        count = 0
        for info in z.infolist():
            if prefix and not info.filename.startswith(prefix):
                continue
            rel = info.filename[len(prefix):]
            if not rel:
                continue
            out = safe_path(dest, rel)
            if info.is_dir():
                os.makedirs(out, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(info) as src, open(out, 'wb') as dst:
                shutil.copyfileobj(src, dst)
            count += 1
        return count


# --- recipe tasks: same names and options as txAdmin's recipe engine ---------------------------

def t_download_file(o, base, ctx):
    path = safe_path(base, o['path'])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(fetch(o['url']))


def t_download_github(o, base, ctx):
    m = GITHUB.match(o['src'])
    if not m or not m.group(3) or not m.group(4):
        raise RuntimeError(f"invalid repository: {o['src']}")
    owner, repo = m.group(3), m.group(4)
    if repo.endswith('.git'):
        repo = repo[:-4]
    # codeload, not api.github.com: GitHub's API allows 60 calls an hour per address, and QBCore
    # alone downloads about 70 repositories. HEAD is the default branch.
    ref = o.get('ref') or 'HEAD'
    data = fetch(f'https://codeload.github.com/{owner}/{repo}/zip/{ref}')
    extract_zip(data, safe_path(base, o['dest']), o.get('subpath') or '')


def t_remove_path(o, base, ctx):
    path = safe_path(base, o['path'])
    if path == os.path.realpath(base):
        raise RuntimeError('cannot remove the deploy folder')
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def t_ensure_dir(o, base, ctx):
    os.makedirs(safe_path(base, o['path']), exist_ok=True)


def t_unzip(o, base, ctx):
    with open(safe_path(base, o['src']), 'rb') as f:
        data = f.read()
    extract_zip(data, safe_path(base, o['dest']), None)


def truthy(v):
    return v is True or v == 'true'


def _merge(src, dest, overwrite):
    if os.path.isdir(src):
        os.makedirs(dest, exist_ok=True)
        for name in os.listdir(src):
            _merge(os.path.join(src, name), os.path.join(dest, name), overwrite)
    elif overwrite or not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src, dest)


def t_move_path(o, base, ctx):
    src, dest = safe_path(base, o['src']), safe_path(base, o['dest'])
    if os.path.exists(dest):
        if not truthy(o.get('overwrite')):
            raise RuntimeError(f"destination already exists: {o['dest']}")
        if os.path.isdir(dest) and os.path.isdir(src):
            _merge(src, dest, True)
            shutil.rmtree(src)
            return
        t_remove_path({'path': o['dest']}, base, ctx)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(src, dest)


def t_copy_path(o, base, ctx):
    src, dest = safe_path(base, o['src']), safe_path(base, o['dest'])
    _merge(src, dest, truthy(o.get('overwrite')))


def t_write_file(o, base, ctx):
    path = safe_path(base, o['file'])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a' if truthy(o.get('append')) else 'w', encoding='utf-8') as f:
        f.write(o['data'])


def t_replace_string(o, base, ctx):
    files = o['file'] if isinstance(o['file'], list) else [o['file']]
    mode = o.get('mode', 'template')
    for rel in files:
        path = safe_path(base, rel)
        with open(path, encoding='utf-8', errors='replace') as f:
            text = f.read()
        if mode == 'all_vars':
            text = replace_vars(text, ctx)
        else:
            repl = replace_vars(o['replace'], ctx) if mode == 'template' else o['replace']
            text = re.sub(js_regex(o['search']), lambda _m: repl, text)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)


def js_regex(pattern):
    # txAdmin uses JavaScript regexes; the recipes only use the common subset, except named groups.
    return pattern.replace('(?<', '(?P<').replace('(?P<=', '(?<=').replace('(?P<!', '(?<!')


def t_connect_database(o, base, ctx):
    import pymysql

    if not ctx.get('dbHost'):
        raise RuntimeError('this server type needs a database: switch to it from the panel, which creates one')
    conn = pymysql.connect(host=ctx['dbHost'], port=int(ctx['dbPort']), user=ctx['dbUsername'],
                           password=ctx['dbPassword'], charset='utf8mb4', autocommit=True,
                           client_flag=pymysql.constants.CLIENT.MULTI_STATEMENTS, connect_timeout=15)
    # The panel made the database. Its user can't create others, so no CREATE DATABASE.
    conn.select_db(ctx['dbName'])
    ctx['dbConnection'] = conn


def t_query_database(o, base, ctx):
    conn = ctx.get('dbConnection')
    if conn is None:
        raise RuntimeError('database connection not found: run connect_database first')
    if 'file' in o:
        with open(safe_path(base, o['file']), encoding='utf-8', errors='replace') as f:
            sql = f.read()
    else:
        sql = o['query']
    with conn.cursor() as cur:
        cur.execute(sql)
        while cur.nextset():
            pass


def t_load_vars(o, base, ctx):
    with open(safe_path(base, o['src']), encoding='utf-8') as f:
        data = json.load(f)
    data.pop('dbConnection', None)
    ctx.update(data)


def t_waste_time(o, base, ctx):
    # Only there to let the GitHub API rest. Downloads here don't use the API.
    pass


def t_nothing(o, base, ctx):
    pass


TASKS = {
    'download_file': t_download_file, 'download_github': t_download_github,
    'remove_path': t_remove_path, 'ensure_dir': t_ensure_dir, 'unzip': t_unzip,
    'move_path': t_move_path, 'copy_path': t_copy_path, 'write_file': t_write_file,
    'replace_string': t_replace_string, 'connect_database': t_connect_database,
    'query_database': t_query_database, 'load_vars': t_load_vars, 'waste_time': t_waste_time,
    'dump_vars': t_nothing,
}


# --- the rest of a deploy ----------------------------------------------------------------------

def read_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)


def reset_database(ctx):
    import pymysql

    conn = pymysql.connect(host=ctx['dbHost'], port=int(ctx['dbPort']), user=ctx['dbUsername'],
                           password=ctx['dbPassword'], database=ctx['dbName'], autocommit=True, connect_timeout=15)
    with conn.cursor() as cur:
        cur.execute('SET FOREIGN_KEY_CHECKS=0')
        cur.execute('SELECT table_name, table_type FROM information_schema.tables WHERE table_schema=%s', (ctx['dbName'],))
        rows = cur.fetchall()
        for name, kind in rows:
            cur.execute(('DROP VIEW `%s`' if kind == 'VIEW' else 'DROP TABLE `%s`') % name.replace('`', '``'))
        cur.execute('SET FOREIGN_KEY_CHECKS=1')
    conn.close()
    log(f'emptied the database ({len(rows)} tables)')


def ensure_admin():
    """txAdmin's owner login, so there is no PIN or Cfx.re step. One-time password: txAdmin asks
    for a new one at the first login. The panel shows it from .skynode/txadmin-login.json."""
    admins = os.path.join(TXDATA, 'admins.json')
    if os.path.exists(admins):
        return
    import bcrypt

    alphabet = string.ascii_letters + string.digits
    password = ''.join(secrets.choice(alphabet) for _ in range(16))
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(11)).decode().replace('$2b$', '$2a$', 1)
    write_json(admins, [{
        '$schema': 1, 'name': 'owner', 'master': True, 'password_hash': hashed,
        'password_temporary': True, 'providers': {}, 'permissions': [],
    }])
    write_json(LOGIN, {'username': 'owner', 'password': password,
                       'created': datetime.now(timezone.utc).isoformat(timespec='seconds')})
    log('made the txAdmin login "owner" (the panel shows its password)')


def yaml12_loader(yaml):
    """txAdmin reads recipes as YAML 1.2, where on/off/yes/no are words, not true/false
    ($onesync: on)."""

    class Loader(yaml.SafeLoader):
        pass

    Loader.yaml_implicit_resolvers = {
        first: [(tag, rx) for tag, rx in resolvers if tag != 'tag:yaml.org,2002:bool']
        for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }
    Loader.add_implicit_resolver('tag:yaml.org,2002:bool', re.compile(r'^(?:true|True|TRUE|false|False|FALSE)$'), list('tTfF'))
    return Loader


LICENSE = re.compile(r'^(cfxk_\w{1,60}_\w{1,20}|\w{32})$')


def has_license():
    return bool(LICENSE.match((os.environ.get('FIVEM_LICENSE') or '').strip()))


def write_txadmin_config(folder, onesync):
    cfg_path = os.path.join(TXDATA, 'default', 'config.json')
    cfg = read_json(cfg_path, {})
    cfg['version'] = 2
    server = cfg.get('server') if isinstance(cfg.get('server'), dict) else {}
    server['dataPath'] = f'{CONTAINER}/txData/{folder}/'
    server['cfgPath'] = 'server.cfg'
    if onesync:
        server['onesync'] = onesync
    # Without a license key the game server can't start, and txAdmin would retry every few seconds
    # until Cfx.re blocks the address. It starts once the key is saved on the panel's txAdmin page.
    server['autoStart'] = has_license()
    cfg['server'] = server
    write_json(cfg_path, cfg)


def main():
    framework = (os.environ.get('FRAMEWORK') or 'cfx').strip().lower()
    if framework not in RECIPES:
        fail(f'unknown server type "{framework}"')
    name, url = RECIPES[framework]
    folder = f'{name}.base'
    deploy = os.path.join(TXDATA, folder)

    os.makedirs(os.path.join(TXDATA, 'default'), exist_ok=True)
    state = read_json(STATE, {})
    cfg = read_json(os.path.join(TXDATA, 'default', 'config.json'), {})
    configured = isinstance(cfg.get('server'), dict) and cfg['server'].get('dataPath')

    if state.get('framework') == framework and os.path.isfile(os.path.join(deploy, 'server.cfg')):
        log(f'{name} is already deployed in txData/{folder}: keeping it')
        ensure_admin()
        return
    if not state and configured:
        # Set up by hand in txAdmin before this deployer existed: leave it alone.
        log('txAdmin already has a server set up: keeping it')
        ensure_admin()
        return

    log(f'deploying {name} into txData/{folder}')
    recipe_text = fetch(url).decode('utf-8', errors='replace')
    import yaml

    recipe = yaml.load(recipe_text, Loader=yaml12_loader(yaml))
    if not isinstance(recipe, dict) or not isinstance(recipe.get('tasks'), list):
        fail('the recipe has no tasks')
    unknown = sorted({t.get('action') for t in recipe['tasks'] if t.get('action') not in TASKS})
    if unknown:
        fail(f'the recipe uses tasks this deployer does not know: {", ".join(map(str, unknown))}')

    port = os.environ.get('SERVER_PORT') or '30120'
    db_host = os.environ.get('SN_DB_HOST', '')
    ctx = dict(recipe.get('variables') or {})
    ctx.update({
        'deploymentID': f'{name}_{secrets.token_hex(3).upper()}',
        'serverName': os.environ.get('SERVER_HOSTNAME') or 'My FiveM server',
        'recipeName': recipe.get('name', name), 'recipeAuthor': recipe.get('author', ''),
        'recipeDescription': recipe.get('description', ''),
        'svLicense': (os.environ.get('FIVEM_LICENSE') or '').strip() if has_license() else 'changeme',
        'maxClients': os.environ.get('MAX_PLAYERS') or '48',
        'serverEndpoints': f'endpoint_add_tcp "0.0.0.0:{port}"\nendpoint_add_udp "0.0.0.0:{port}"',
        'addPrincipalsMaster': '# Skynode: add your admins here, for example:\n# add_principal identifier.fivem:1234567 group.admin',
        'dbHost': db_host, 'dbPort': int(os.environ.get('SN_DB_PORT') or 3306),
        'dbUsername': os.environ.get('SN_DB_USER', ''), 'dbPassword': os.environ.get('SN_DB_PASS', ''),
        'dbName': os.environ.get('SN_DB_NAME', ''), 'dbDelete': False,
    })
    full_host = ctx['dbHost'] if ctx['dbPort'] == 3306 else f"{ctx['dbHost']}:{ctx['dbPort']}"
    ctx['dbConnectionString'] = f"mysql://{ctx['dbUsername']}:{ctx['dbPassword']}@{full_host}/{ctx['dbName']}?charset=utf8mb4"

    needs_db = any(t.get('action') == 'connect_database' for t in recipe['tasks'])
    if needs_db and not db_host:
        fail(f'{name} needs a database. Switch to it from the panel\'s txAdmin page: it creates the database.')
    if needs_db and os.environ.get('SN_DB_RESET') == '1':
        reset_database(ctx)

    if os.path.exists(deploy):
        kept = f"{name}.{datetime.now().strftime('%Y%m%d-%H%M%S')}.old"
        os.rename(deploy, os.path.join(TXDATA, kept))
        log(f'kept the previous files in txData/{kept}')
    os.makedirs(deploy)

    total = len(recipe['tasks'])
    for i, task in enumerate(recipe['tasks'], 1):
        action = task['action']
        log(f'[{i}/{total}] {action} {task.get("src") or task.get("url") or task.get("path") or task.get("file") or ""}')
        try:
            TASKS[action](task, deploy, ctx)
        except Exception as e:  # noqa: BLE001 - reported, deploy marked failed
            with open(os.path.join(deploy, '_DEPLOY_FAILED_DO_NOT_USE'), 'w') as f:
                f.write(f'Task {i} ({action}) failed: {e}\n')
            fail(f'task {i} ({action}) failed: {e}')
    if ctx.get('dbConnection'):
        ctx['dbConnection'].close()

    for need in ('resources', 'server.cfg'):
        if not os.path.exists(os.path.join(deploy, need)):
            fail(f"the recipe didn't create {need}")
    t_replace_string({'mode': 'all_vars', 'file': './server.cfg'}, deploy, ctx)

    write_txadmin_config(folder, recipe.get('$onesync'))
    ensure_admin()
    write_json(STATE, {'framework': framework, 'folder': folder, 'recipe': recipe.get('name', name),
                       'deployed': datetime.now(timezone.utc).isoformat(timespec='seconds')})
    log(f'{name} is ready in txData/{folder}')


if __name__ == '__main__':
    main()
