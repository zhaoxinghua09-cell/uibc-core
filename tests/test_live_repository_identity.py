"""Live identity pointers must name the repository that exists; history must not be rewritten.

The repository moved from `zhaoxinghua09-cell/uibc-core` to `UIBC/uibc-core`. GitHub
answers with a 301, so nothing appears broken - which is exactly why the drift
survived thirty rounds of resealing. A machine reading `codemeta.json`, `sbom.spdx.json`
or `.well-known/ai.json` got an owner that no longer owns the repository.

Two kinds of mention live in this repository and they must not be treated alike:

* **Live pointers** - what a reader or a crawler dereferences today: clone commands,
  issue tracker, code repository, SBOM download location, the ownership namespace.
  These name the repository that exists now.
* **Dated records** - `anchors/pins/*.json` say `measured: gh api repos/...` with the
  date of that measurement, and the Software Heritage link names the origin that was
  actually archived. Rewriting those would forge a measurement that never happened.

One identifier is deliberately frozen: the MCP registry name
`io.github.zhaoxinghua09-cell/uibc-core` was assigned at publication. It is an account
handle inside a registry, not a URL, and renaming it here would not rename the listing.
"""

import json
import os

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = "UIBC/uibc-core"
WAS = "zhaoxinghua09-cell/uibc-core"


def read(rel):
    path = os.path.join(HERE, rel)
    if not os.path.exists(path):
        # The sdist ships the package, not the repository's identity metadata
        # (.well-known/, README.en.md, partOfEcosystem.json are not in it).
        # Identity is a property of the repository tree, so a package test cannot
        # judge it - but it must say so rather than pass on a missing file.
        pytest.skip("%s is not shipped in this tree (sdist); identity is checked on the repository" % rel)
    with open(path, encoding="utf-8") as f:
        return f.read()


def load(rel):
    return json.loads(read(rel))


def test_codemeta_names_the_repository_that_exists():
    meta = load("codemeta.json")
    assert meta["codeRepository"] == "https://github.com/" + NOW
    assert meta["issueTracker"] == "https://github.com/" + NOW + "/issues"


def test_sbom_download_location_names_the_repository_that_exists():
    sbom = load("sbom.spdx.json")
    # 命名空间里的版本取自包自身，不写死：写死 0.3.0 曾在 0.5.8 重新生成 SBOM
    # 之后把一条正确的指针判成漂移。
    from uibc_core import __version__
    assert sbom["documentNamespace"] == "https://github.com/" + NOW + "/spdx/" + __version__
    pkg = sbom["packages"][0]
    assert pkg["downloadLocation"] == "https://github.com/" + NOW


def test_the_well_known_identity_files_name_the_current_namespace():
    assert load(".well-known/ai.json")["repository"] == NOW
    assert load(".well-known/uibc-ownership.json")["namespace"] == NOW


def test_readme_clone_commands_point_at_the_current_repository():
    for rel in ("README.md", "README.en.md"):
        text = read(rel)
        assert "github.com/" + NOW in text, rel
        # Any *clone* or *issues* URL still on the old owner is drift.
        for line in text.splitlines():
            if "git clone" in line or "/issues" in line or "blob/main" in line:
                assert WAS not in line, (rel, line)


def test_the_mcp_registry_name_is_left_alone():
    readme = read("README.md")
    line = [l for l in readme.splitlines() if "mcp-name" in l]
    assert line, "the mcp-name comment disappeared"
    assert "io.github.zhaoxinghua09-cell/uibc-core" in line[0], (
        "the MCP registry name is an assigned identifier, not a URL: changing it here "
        "would not change the listing")


def test_dated_records_keep_the_name_they_measured():
    pins_dir = os.path.join(HERE, "anchors", "pins")
    if not os.path.isdir(pins_dir):
        pytest.skip("anchors/pins is not shipped in this tree (sdist); the dated records live in the repository")
    pins = sorted(os.listdir(pins_dir))
    assert pins, "the pins directory is empty"
    mentions = [p for p in pins
                if WAS in read(os.path.join("anchors", "pins", p))]
    assert mentions, (
        "the pins were taken under the old name; a repository that no longer says so "
        "has rewritten a measurement instead of recording it")


def test_the_software_heritage_origin_is_not_rewritten():
    readme = read("README.md")
    assert "archive.softwareheritage.org" in readme
    line = [l for l in readme.splitlines() if "archive.softwareheritage.org" in l][0]
    assert "zhaoxinghua09-cell" in line, (
        "that archive was crawled under the old name; the link has to name the origin "
        "it was actually taken from")


def test_the_enrty_checker_names_the_repository_the_reader_will_reach():
    """The checker asserts the printed URL answers; it has to name that repository.

    Measured 2026-12-09: `--probe` fetched
    https://github.com/UIBC/uibc-core/raw/main/conformance/uibc-conformance-0.5.8.zip,
    got 389203 bytes, and matched the pin's sha256 - so the moved name is not a
    broken entry point, it is the entry point.
    """
    source = read(os.path.join("tools", "check_outsider_entry.py"))
    assert 'REPO_SLUG = "UIBC/uibc-core"' in source
    assert "zhaoxinghua09-cell/uibc-core" not in source.split("REPO_SLUG =")[1].split("\n")[0]


def test_the_audit_kit_prints_the_current_repository():
    text = read(os.path.join("docs", "AUDIT-KIT.md"))
    assert "github.com/UIBC/uibc-core" in text


def test_machine_read_discovery_files_name_the_current_owner():
    """Crawlers and package indexes dereference these; a 301 is not a fix for them.

    server.json is excluded on purpose: its `name` is a registry identifier, and its
    icon URL is a jsdelivr path pinned to the pre-rename owner - a CDN does not follow
    GitHub's 301, so that asset has to be corrected by re-pinning it, not by find-replace.
    """
    for rel in [
        "ai/manifest.json",
        "partOfEcosystem.json",
        "schema.jsonld",
        "llms.txt",
        "pyproject.toml",
        "verify.html",
        "index.html",
        ".zenodo.json",
    ]:
        text = read(rel)
        assert "github.com/UIBC/uibc-core" in text, rel
        assert "github.com/zhaoxinghua09-cell/uibc-core" not in text, rel


def test_the_registry_descriptor_keeps_its_name_and_moves_its_urls():
    """server.json: the assigned registry name is frozen; the URLs a client dereferences are not.

    The icon path was the one place I previously argued had to stay on the old owner because
    "a CDN does not follow GitHub's 301". That was an assumption, and it was wrong: measured
    on 2026-12-10, both jsdelivr paths returned 200 and 588 bytes with the same sha256
    (017574ba54cf0cd5...), so the canonical owner is used and the v0.3.3 tag pin is kept -
    that tag names the release, not a measurement.
    """
    server = load("server.json")
    assert server["name"] == "io.github.zhaoxinghua09-cell/uibc-core", (
        "the registry name was assigned at publication; renaming it here would not rename "
        "the listing and would make this file lie about which entry is registered")
    assert server["websiteUrl"] == "https://github.com/" + NOW
    assert server["repository"]["url"] == "https://github.com/" + NOW
    icon = server["icons"][0]["src"]
    assert "cdn.jsdelivr.net/gh/" + NOW + "@v0.3.3/icon.svg" in icon


def test_the_citation_files_name_the_repository_that_exists():
    cff = read("CITATION.cff")
    assert 'repository-code: "https://github.com/%s"' % NOW in cff
    bib = read("CITATION.bib")
    assert "url          = {https://github.com/%s}" % NOW in bib
