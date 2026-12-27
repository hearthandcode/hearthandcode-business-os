# Quickstart

Five minutes from a fresh clone to a module in the registry.

```bash
git clone https://github.com/hearthandcode/hearthandcode-business-os
cd hearthandcode-business-os

cp bos/config.example.yaml bos/config.yaml      # set postgres + root
createdb bos && sed 's/pi_exocore_dev/'$USER'/g' bos/migrations/0001-bos.sql | psql -d bos -f -

mkdir -p ~/devel/bos && cp -R examples/starter ~/devel/bos/starter
cp bos/sources.example.yaml bos/sources.yaml
python3 tools/bos_sync.py
psql -d bos -c "select id, kind, title from bos.modules"

python3 tools/bos_serve.py --port 5292 &
curl -s http://127.0.0.1:5292/api/v1/modules
```

Add a module: edit `~/devel/bos/starter/bos/module.yaml` (or add a
`bos/modules.yaml`), then `python3 tools/bos_sync.py`.

Add docs + semantic search: `INSTALL.md` §6 (LanceDB). The surface: §7.

Full runbook: `INSTALL.md`.
