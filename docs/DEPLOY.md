# Running it yourself

Execution order 22 asks that "a user moves to their own deployment environment" be a
scenario with a route, not a sentence. This is the route. Everything below runs
without contacting us; nothing here needs a licence key, an account, or a call home.

## 1. The verifier alone, from a wheel

```
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install uibc-core==0.5.8
uibc verify --help
```

The verifier has no third-party dependency; Ed25519 is implemented in the package.
`pip install uibc-core` also gives you `uibc-mcp`, the MCP surface, if you want an
agent to call it.

## 2. The whole tree, from source

```
git clone --depth 1 https://github.com/UIBC/uibc-core
cd uibc-core
pip install -e ".[verify,interop,conformance]"
python -m unittest discover -s tests -p "test_*.py"
python tools/portability_gate.py --check
```

The last line is the one that matters for an exit: it recomputes the export bundle
from the tree and compares it with the committed bundle. If the two disagree, either
your copy moved or ours did, and the difference is named.

## 3. Container

`deploy/Dockerfile` builds the verifier and the registry server; `deploy/nginx-gateway.conf`
is the reverse proxy we use in front of it. It is a reference deployment, not a
supported product: we ship the file, not an SLA.

```
docker build -f deploy/Dockerfile -t uibc-core .
docker run --rm -p 8080:8080 uibc-core
```

## 4. Taking your data with you

```
python tools/portability_gate.py            # writes governance/export-bundle.json
```

The bundle is one JSON document with eight kinds of record, every file carried
verbatim up to 256 KiB and named by sha256 above that. `docs/PORTABILITY.md`
explains what is inside; `uibc_core/portability.py` explains why it is built this way.

Two honest limits, written here rather than discovered by you:

- **There is no hosted export endpoint.** Export is a CLI run against a checkout.
  An organisation without git cannot use it as it stands.
- **Re-verifying offline works only for embedded files.** Anything carried by
  reference can be checked against its sha256 but not re-read; the bundle marks
  those entries `embedded: false` instead of pretending.

## 5. Stopping

Delete the deployment. There is no licence server to notify, no telemetry to
disable, and no credential of ours inside your instance. The keys you generated are
yours; `docs/assurance/REVOCATION-DEMO.md` shows the revocation record format if you
want to publish that you revoked them.