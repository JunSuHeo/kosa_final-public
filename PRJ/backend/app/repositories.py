"""Read-only Git access and bounded, commit-specific source analysis."""

from contextlib import contextmanager
import copy
import hashlib
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import subprocess
import threading
import time
from urllib.parse import quote
from uuid import uuid4

from fastapi import HTTPException
import httpx
from psycopg import Error as DatabaseError

from psycopg.types.json import Jsonb

from .config import settings
from .db import connect, session
from .github_connection import connected_token
from . import source_knowledge

log = logging.getLogger(__name__)

LOCAL_ANALYSIS_VERSION = "git-text.v1"
GITHUB_ANALYSIS_VERSION = "git-text.v2"
MAX_FILES = 360
MAX_FILE_BYTES = 40_000
MAX_TOTAL_BYTES = 2_400_000
MAX_MODEL_BYTES = 32_000
MAX_TREE_BYTES = 1_000_000
LOCAL_ANALYSIS_SECONDS = 60
RULE_FILES = {"agents.md", "readme", "readme.md", "makefile", "contributing.md", "package.json", "pyproject.toml",
              "pom.xml", "build.gradle", "tsconfig.json", "go.mod", "cargo.toml"}
SOURCE_SUFFIXES = {
    ".md", ".py", ".ts", ".tsx", ".js", ".jsx", ".vue", ".svelte", ".java",
    ".kt", ".cs", ".go", ".rs", ".rb", ".php", ".sql", ".xml", ".html", ".css",
    ".scss", ".json", ".yaml", ".yml", ".toml", ".jsp", ".xaml", ".swift",
}
EXCLUDED_DIRS = {
    "node_modules", "vendor", "dist", "build", "target", "coverage", "bin", "obj",
    "data", "dumps", "secrets", "credentials", "logs", "uploads", "backup", "backups",
}
SECRET = re.compile(
    r"-----BEGIN [^-\n]+PRIVATE KEY-----|"
    r"(?i:\b(?:github_pat_|gh[pousr]_|sk-(?:proj-|or-v1-)?)[a-z0-9_\-]{16,})|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bAIza[\w-]{35}\b|"
    r"(?i:\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|client[_-]?secret|authorization)"
    r"""['"]?\s*[:=]\s*['"](?:[^'"\n]{4,})['"])|"""
    r"(?i:\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|https?)://[^\s/@:]+:[^\s/@]+@)|"
    r"\beyJ[\w-]+\.eyJ[\w-]+\.[\w-]+\b|"
    r"\b\d{6}-[1-4]\d{6}\b|\b01[016789][- ]\d{3,4}[- ]\d{4}\b|"
    r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"
)


class RepositoryError(RuntimeError):
    pass


def git(args, *, directory=None, deadline, limit=8192):
    env = {
        "PATH": os.defpath + ":/opt/homebrew/bin:/usr/local/bin",
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0",
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
        "GIT_ALLOW_PROTOCOL": "", "LC_ALL": "C",
    }
    command = ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "log.showSignature=false"]
    if directory:
        # A validated, read-only bind mount can have a different owner from the worker.
        # Trust only this checked path; never change Git's global safety configuration.
        command += ["-c", "safe.directory=" + str(directory), "-C", str(directory)]
    try:
        with subprocess.Popen(command + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=env) as proc, selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ)
            output = bytearray()
            try:
                while time.monotonic() < deadline and sel.select(deadline - time.monotonic()):
                    chunk = os.read(proc.stdout.fileno(), min(65536, limit + 1 - len(output)))
                    if not chunk:
                        if proc.wait(timeout=max(0.01, deadline - time.monotonic())):
                            raise RepositoryError("Git 저장소 또는 지정한 참조에 접근할 수 없습니다.")
                        return bytes(output)
                    output.extend(chunk)
                    if len(output) > limit:
                        raise RepositoryLimit("Git 응답이 분석 상한을 초과했습니다.")
                raise RepositoryLimit("저장소 분석 시간이 상한을 초과했습니다.")
            finally:
                if proc.poll() is None:
                    proc.kill()
    except (OSError, subprocess.TimeoutExpired):
        raise RepositoryError("Git 작업을 완료할 수 없습니다.") from None


def local_path(repository):
    configured = settings().local_repository_root
    parts = PurePosixPath(repository).parts
    if (settings().app_env != "local" or not configured or not parts
            or repository.startswith("/") or "\\" in repository
            or ".." in parts or ".git" in parts or any(ord(ch) < 32 for ch in repository)):
        raise RepositoryError("허용된 로컬 저장소의 상대 경로를 입력해 주세요.")
    root = settings().local_repository_root_resolved
    path = root.joinpath(*parts)
    try:
        valid = path.resolve() == path and path.is_dir() and (path / ".git").is_dir()
    except (OSError, RuntimeError):
        valid = False
    if not valid:
        raise RepositoryError("허용 경로에 일반 Git 저장소가 필요합니다.")
    return path


def local_gitdir(path, deadline):
    metadata = path / ".git"
    # Local mounts must be operator-controlled. Reject worktree indirection, links,
    # alternate object stores and config includes before starting Git.
    if metadata.is_symlink() or any((metadata / p).exists() for p in (
        "commondir", "objects/info/alternates", "objects/info/http-alternates",
    )):
        raise RepositoryError("연결된 Git 메타데이터는 로컬 분석에서 지원하지 않습니다.")
    for directory, dirs, files in os.walk(metadata):
        if time.monotonic() >= deadline:
            raise RepositoryLimit("저장소 분석 시간이 상한을 초과했습니다.")
        if any((Path(directory) / name).is_symlink() for name in dirs + files):
            raise RepositoryError("Git 메타데이터의 심볼릭 링크는 지원하지 않습니다.")
    config = metadata / "config"
    if config.exists():
        with config.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384 or re.search(
            rb"(?im)^\s*\[\s*(include|filter|extensions|fsmonitor|diff|core\.)|"
            rb"(?im:^\s*(?:fsmonitor|worktree|attributesfile|hookspath)\s*=)", raw
        ):
            raise RepositoryError("외부 설정 또는 실행을 참조하는 Git 저장소는 지원하지 않습니다.")


def github_url(repository):
    match = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?", repository)
    if not match or match.group(1).split("/")[-1] in {".", ".."}:
        raise RepositoryError("https://github.com/소유자/저장소 형식의 URL을 입력해 주세요.")
    return "https://github.com/" + match.group(1).lower()


def github_token(owner):
    s = settings()
    token = s.github_user_tokens.get(owner)
    if not token and s.app_env == "local" and s.auth_mode == "mock" and owner == "demo-user":
        token = s.github_local_token
    return token or None


def resolve(source):
    deadline = time.monotonic() + 20
    ref = source["ref"]
    if source["kind"] == "local":
        path = local_path(source["repository"])
        local_gitdir(path, deadline)
        if ref != "HEAD":
            git(["check-ref-format", "refs/heads/" + ref], deadline=deadline)
        revision = ref if ref == "HEAD" else "refs/heads/" + ref
        sha = git(["rev-parse", "--verify", revision + "^{commit}"], directory=path, deadline=deadline).strip()
        dirty = bool(git(["status", "--porcelain", "-uno", "--ignore-submodules=all"], directory=path, deadline=deadline, limit=MAX_TREE_BYTES))
        if not dirty:
            dirty = bool(git(["ls-files", "--others", "--exclude-standard", "--directory"],
                             directory=path, deadline=deadline, limit=MAX_TREE_BYTES))
    else:
        git(["check-ref-format", "refs/heads/" + ref], deadline=deadline)
        path = "branches/" + quote(ref, safe="")
        with github_repository(source, path, deadline) as (_, branch):
            sha = str(branch.get("commit", {}).get("sha", "")).encode()
        dirty = False
    if not re.fullmatch(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})", sha):
        raise RepositoryError("커밋을 확인할 수 없습니다.")
    return sha.decode(), dirty


def analysis_version(source):
    version = GITHUB_ANALYSIS_VERSION if source["kind"] == "github" else LOCAL_ANALYSIS_VERSION
    if settings().source_graphify_binary:
        # v4 graphs carry Graphify communities for hybrid retrieval; v3 keeps the unclustered graph.
        return version + (".knowledge-v4" if settings().source_hybrid_retrieval else ".knowledge-v3")
    return version


def schedule(c, source, sha, dirty):
    version = analysis_version(source)
    c.execute(
        "INSERT INTO studio_code_snapshots(id,source_id,commit_sha,analysis_version,dirty,status) "
        "VALUES (%s,%s,%s,%s,%s,'queued') ON CONFLICT(source_id,commit_sha,analysis_version) DO NOTHING",
        (uuid4(), source["id"], sha, version, dirty),
    )
    return c.execute(
        "SELECT id,commit_sha,analysis_version,dirty,status,error,created_at FROM studio_code_snapshots "
        "WHERE source_id=%s AND commit_sha=%s AND (analysis_version=%s OR analysis_version LIKE %s) "
        "ORDER BY created_at DESC, id DESC LIMIT 1",
        (source["id"], sha, version, version + ".retry-%"),
    ).fetchone()


def exclusion(path, mode, size):
    p = PurePosixPath(path.lower())
    if mode not in {"100644", "100755"}:
        return "non_regular"
    if any(part.startswith(".") or part in EXCLUDED_DIRS for part in p.parts[:-1]):
        return "excluded_directory"
    if (p.name.startswith(".") or re.search(r"(?:^|[._-])(?:env|secret|credentials?|passwords?|private|dump|seed|fixture|lock)(?:[._-]|$)", p.name)
            or p.name.endswith((".min.js", ".map")) or (p.name not in RULE_FILES and p.suffix not in SOURCE_SUFFIXES)):
        return "excluded_file_type"
    if size > MAX_FILE_BYTES:
        return "file_limit"
    return None


def git_entries(directory, sha, deadline):
    tree = git(["ls-tree", "-rlz", "--full-tree", sha], directory=directory, deadline=deadline, limit=MAX_TREE_BYTES)
    for row in tree.split(b"\0")[:-1]:
        header, name = row.split(b"\t", 1)
        mode, _, oid, size = header.decode().split()
        yield name.decode("utf-8", errors="replace"), mode, oid, int(size) if size != "-" else 0


class GitHubAccessError(RepositoryError):
    pass


@contextmanager
def github_repository(source, path, deadline=None):
    owner = source["owner_id"]
    legacy_token = github_token(owner)
    connection_error = None
    try:
        app_token = connected_token(owner)
    except HTTPException as error:
        app_token, connection_error = None, str(error.detail)
    token = app_token or legacy_token
    repository = github_url(source["repository"]).removeprefix("https://github.com/")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10"}
    if token:
        headers["Authorization"] = "Bearer " + token
    with httpx.Client(base_url=f"https://api.github.com/repos/{repository}/", headers=headers,
                      timeout=10, trust_env=False, follow_redirects=False) as client:
        try:
            first = github_get(client, path, deadline=deadline)
        except GitHubAccessError:
            if not app_token or app_token == legacy_token:
                if connection_error:
                    raise RepositoryError(connection_error) from None
                raise
            if legacy_token:
                client.headers["Authorization"] = "Bearer " + legacy_token
            else:
                del client.headers["Authorization"]
            first = github_get(client, path, deadline=deadline)
        yield client, first


def github_get(client, path, *, deadline=None, raw=False):
    remaining = deadline - time.monotonic() if deadline is not None else None
    if remaining is not None and remaining <= 0:
        raise RepositoryLimit("저장소 분석 시간이 상한을 초과했습니다.")
    try:
        headers = {"Accept": "application/vnd.github.raw+json"} if raw else {}
        with client.stream("GET", path.lstrip("/"), headers=headers,
                           timeout=10 if remaining is None else min(10, remaining)) as response:
            if response.status_code in {403, 429} and response.headers.get("X-RateLimit-Remaining") == "0":
                raise RepositoryLimit("GitHub 읽기 한도에 도달했습니다.")
            if response.status_code == 401:
                raise GitHubAccessError("GitHub 권한을 확인할 수 없습니다. GitHub를 다시 연결해 주세요.")
            if response.status_code in {403, 404}:
                raise GitHubAccessError("GitHub 저장소 또는 지정한 참조에 접근할 수 없습니다.")
            if response.status_code != 200:
                raise RepositoryError("GitHub 저장소 또는 지정한 참조에 접근할 수 없습니다.")
            data = bytearray()
            for chunk in response.iter_bytes(chunk_size=8192):
                if deadline is not None and time.monotonic() >= deadline:
                    raise RepositoryLimit("저장소 분석 시간이 상한을 초과했습니다.")
                data.extend(chunk)
        return bytes(data) if raw else json.loads(data)
    except (httpx.HTTPError, ValueError) as error:
        if (remaining is not None and isinstance(error, httpx.TimeoutException)
                and (remaining <= 10 or time.monotonic() >= deadline)):
            raise RepositoryLimit("저장소 분석 시간이 상한을 초과했습니다.") from None
        raise RepositoryError("GitHub 저장소를 읽을 수 없습니다.") from None


class RepositoryLimit(RepositoryError):
    pass


def inspect_tree(entries, read_blob, *, priorities=(), tree_truncated=False):
    candidates, excluded = [], {}
    for path, mode, oid, size in entries:
        reason = exclusion(path, mode, size)
        if not reason and ("\ufffd" in path or any(ord(ch) < 32 for ch in path) or SECRET.search(path)):
            reason = "sensitive_or_invalid_name"
        if reason:
            excluded[reason] = excluded.get(reason, 0) + 1
        else:
            candidates.append((path, oid, size))
    def priority(file):
        path = file[0]
        parts = PurePosixPath(path.lower())
        return (
            parts.name not in RULE_FILES,
            not any(path == prefix or path.startswith(prefix + "/") for prefix in priorities),
            path.count("/"),
            path,
        )

    candidates.sort(key=priority)
    manifest, files = [], {}
    total = 0
    for index, (path, oid, size) in enumerate(candidates):
        if index >= MAX_FILES or total + size > MAX_TOTAL_BYTES:
            reason = "analysis_limit"
        else:
            try:
                data = read_blob(oid)
            except RepositoryLimit:
                excluded["analysis_limit"] = excluded.get("analysis_limit", 0) + len(candidates) - index
                break
            if len(data) != size:
                raise RepositoryError("고정 커밋 파일의 크기를 검증할 수 없습니다.")
            total += len(data)
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError:
                content = None
            if content is None or "\0" in content:
                reason = "binary"
            elif SECRET.search(content):
                reason = "sensitive_content"
            else:
                digest = hashlib.sha256(data).hexdigest()
                files[path] = content
                manifest.append({"path": path, "sha256": digest, "bytes": size})
                continue
        excluded[reason] = excluded.get(reason, 0) + 1
    if tree_truncated:
        excluded["tree_truncated"] = 1
    if not files:
        raise RepositoryError("읽기 상한 안에서 분석할 수 있는 텍스트 파일이 없습니다.")
    return {"manifest": manifest, "files": files, "excluded": excluded, "bytes_read": total}


def analyze(source, snapshot):
    sha = snapshot["commit_sha"]
    if source["kind"] == "local":
        deadline = time.monotonic() + LOCAL_ANALYSIS_SECONDS
        path = local_path(source["repository"])
        local_gitdir(path, deadline)
        return inspect_tree(
            git_entries(path, sha, deadline),
            lambda oid: git(["cat-file", "blob", oid], directory=path, deadline=deadline, limit=MAX_FILE_BYTES),
            priorities=source.get("analysis_paths", []),
        )
    with github_repository(source, f"git/commits/{sha}") as (client, commit):
        tree_sha = commit["tree"]["sha"]
        tree = github_get(client, f"git/trees/{tree_sha}?recursive=1")
        entries = (
            (item["path"], item["mode"], item["sha"], item.get("size", 0))
            for item in tree["tree"] if item["type"] != "tree"
        )

        def read_blob(oid):
            content = github_get(client, f"git/blobs/{oid}", raw=True)
            if hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest() != oid:
                raise RepositoryError("GitHub 파일의 객체 해시를 검증할 수 없습니다.")
            return content

        return inspect_tree(entries, read_blob, priorities=source.get("analysis_paths", []),
                            tree_truncated=tree.get("truncated", False))


def source_history(source, sha, files):
    deadline = time.monotonic() + 25
    if source["kind"] == "local":
        path = local_path(source["repository"])
        local_gitdir(path, deadline)
        commits = git(["log", "-n", "20", "--no-show-signature", "--format=%H", sha, "--"],
                      directory=path, deadline=deadline).decode().splitlines()
        items = []
        for commit_sha in commits:
            if not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
                continue
            message = git(["show", "-s", "--no-show-signature", "--format=%B", commit_sha, "--"], directory=path,
                          deadline=deadline, limit=32_000).decode("utf-8", errors="replace")
            changed = git(["diff-tree", "--root", "-m", "--no-renames", "--no-ext-diff", "--no-textconv", "--no-commit-id", "--name-only",
                           "-r", "-z", commit_sha, "--"], directory=path, deadline=deadline,
                          limit=256_000).decode("utf-8", errors="replace").split("\0")
            items.append((commit_sha, message, changed))
        return history_documents(items, files)
    with github_repository(source, f"commits?sha={quote(sha, safe='')}&per_page=10", deadline=deadline) as (client, commits):
        items = []
        for entry in commits:
            commit_sha = entry["sha"]
            if not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
                continue
            commit = github_get(client, f"commits/{commit_sha}?per_page=100", deadline=deadline)
            items.append((commit_sha, commit["commit"]["message"], [f["filename"] for f in commit["files"]]))
        return history_documents(items, files)


def history_documents(items, files):
    history = []
    for sha, message, paths in items:
        scope = list(dict.fromkeys(path for path in paths if path in files))
        if scope and re.fullmatch(r"[0-9a-f]{40}", sha) and message.strip() and not SECRET.search(message):
            history.append({"sha": sha, "paths": scope, "message": message.replace("\0", "").strip()[:3000]})
    return history


def process_analysis(snapshot_id):
    with session() as lease:
        lease.autocommit = True
        if not lease.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,3)) AS locked",
                             (str(snapshot_id),)).fetchone()["locked"]:
            return
        snapshot = lease.execute(
            "UPDATE studio_code_snapshots SET status='running',error=NULL "
            "WHERE id=%s AND status IN ('queued','running') RETURNING *", (snapshot_id,)
        ).fetchone()
        if not snapshot:
            return
        source = lease.execute("SELECT * FROM studio_sources WHERE id=%s", (snapshot["source_id"],)).fetchone()
        try:
            if snapshot["analysis_version"].split(".retry-", 1)[0] != analysis_version(source):
                raise RepositoryError("분석 버전이 변경되었습니다. 새 스냅샷을 요청해 주세요.")
            result = analyze(source, snapshot)
        except (RepositoryError, OSError, KeyError, TypeError, ValueError) as error:
            lease.execute("UPDATE studio_code_snapshots SET status='failed',error=%s WHERE id=%s",
                          (str(error) if isinstance(error, RepositoryError) else "저장소를 읽을 수 없습니다.", snapshot_id))
        else:
            if settings().source_graphify_binary:
                stage = "graph"
                try:
                    graph = source_knowledge.build_graph(result["files"], settings().source_graphify_binary,
                                                        hybrid=settings().source_hybrid_retrieval)
                    try:
                        history = source_history(source, snapshot["commit_sha"], result["files"])
                    except (RepositoryError, OSError, KeyError, TypeError, ValueError):
                        history = []
                        result["knowledge_history"] = "unavailable"
                    stage = "embedding_or_storage"
                    with lease.transaction():
                        source_knowledge.save(lease, snapshot_id, graph, result["files"], history)
                        result["knowledge_status"] = "ready"
                        result["knowledge_history_count"] = len(history)
                        lease.execute("UPDATE studio_code_snapshots SET status='ready',analysis=%s WHERE id=%s",
                                      (Jsonb(result), snapshot_id))
                    return
                except (source_knowledge.KnowledgeError, DatabaseError, httpx.HTTPError, subprocess.SubprocessError,
                        OSError, KeyError, TypeError, ValueError):
                    result["knowledge_status"] = "failed"
                    result["knowledge_failure_stage"] = stage
            lease.execute("UPDATE studio_code_snapshots SET status='ready',analysis=%s WHERE id=%s",
                          (Jsonb(result), snapshot_id))


# A ready snapshot's analysis never changes: studio_code_snapshot_guard rejects every UPDATE and DELETE of a ready
# row, and process_analysis writes the analysis only with the move to ready. So a ready analysis (up to a few MB of
# jsonb, a slow read from a remote database) is kept per snapshot id, newest used last. Each caller gets its own
# deep copy (file texts are immutable strings, so this copies only the dict and list structure).
ANALYSES = {}
MAX_ANALYSES = 8
ANALYSIS_LOCK = threading.Lock()


def cached_analysis(snapshot_id):
    with ANALYSIS_LOCK:
        analysis = ANALYSES.pop(str(snapshot_id), None)
        if analysis is not None:
            ANALYSES[str(snapshot_id)] = analysis
    return copy.deepcopy(analysis)


def keep_analysis(row):
    """Cache the analysis of a row read whole; only a ready row qualifies."""
    if row["status"] != "ready":
        return
    with ANALYSIS_LOCK:
        ANALYSES.pop(str(row["id"]), None)
        ANALYSES[str(row["id"])] = copy.deepcopy(row["analysis"])
        while len(ANALYSES) > MAX_ANALYSES:
            ANALYSES.pop(next(iter(ANALYSES)), None)


RRF_K = 60
GRAPH_WEIGHT = 0.5  # graph neighbours are indirect evidence; let direct matches lead
RRF_DEPTH = 20  # only each retriever's top paths vote; long noisy tails would otherwise outvote strong single hits
MAX_RULE_FILES = 3
FUSE_KEYWORD = True  # False fuses only the vector and graph ranks; keyword scores still order chunks in a file
KEYWORD_WEIGHT = 0.5  # word matches on Korean labels and comments outvoted embeddings (docs/retrieval-tuning-llm-compare-results-2026-12-07.md)
LLM_PICK_WEIGHT = 2  # the LLM's file pick as one more vote; chosen in the same document, section 3 (simulated)
DEMOTE_TESTS = True
TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "e2e"}
TEST_NAME = re.compile(r"^test_.*\.py$|_test\.(?:py|go)$|\.(?:test|spec)\.[jt]sx?$|(?:Test|Tests|IT)\.java$")
TEST_REQUEST = re.compile(r"테스트|(?i:\btests?\b|\bspecs?\b)")


def is_test(path):
    parts = PurePosixPath(path).parts
    return any(part.lower() in TEST_DIRS for part in parts[:-1]) or bool(TEST_NAME.search(parts[-1]))


def evidence_item(snapshot, path, offset, quote, digest):
    end = offset + len(quote.split("\n"))
    identity = f"{snapshot['id']}:{path}:{offset + 1}:{end}"
    return {
        "id": "code-" + hashlib.sha256(identity.encode()).hexdigest()[:24],
        "path": path, "sha256": digest, "start_line": offset + 1,
        "end_line": end, "quote": quote,
    }


def take_evidence(snapshot, chunks, budget=MAX_MODEL_BYTES, count=40):
    """Keep chunks in order within the byte/count budget and at most three per file."""
    evidence, total = [], 0
    selected_paths = {}
    for path, offset, quote, digest in chunks:
        if selected_paths.get(path, 0) >= 3:
            continue
        item = evidence_item(snapshot, path, offset, quote, digest)
        size = len(json.dumps(item, ensure_ascii=False).encode())
        if total + size + 2 <= budget and len(evidence) < count:
            evidence.append(item)
            selected_paths[path] = selected_paths.get(path, 0) + 1
            total += size + 2
    return evidence, total


def fuse(*rankings, weights=None):
    """Weighted reciprocal rank fusion of path lists; ties keep path order."""
    scores = {}
    for ranking, weight in zip(rankings, weights or [1] * len(rankings)):
        for rank, path in enumerate(ranking[:RRF_DEPTH]):
            scores[path] = scores.get(path, 0) + weight / (RRF_K + rank + 1)
    return sorted(scores, key=lambda path: (-scores[path], path))


EMBED = object()  # planning_context embeds the request itself


def planning_vector(snapshot_id, request):
    """Embed the request before a locking transaction starts; None makes planning_context use keyword_graph."""
    if not (settings().source_hybrid_retrieval and settings().source_embedding_url and snapshot_id):
        return None
    try:
        with connect() as c:
            if not c.execute("SELECT to_regclass('public.studio_source_knowledge') IS NOT NULL AS present").fetchone()["present"]:
                return None
            index = c.execute("SELECT embedding_model FROM studio_source_knowledge WHERE snapshot_id=%s",
                              (snapshot_id,)).fetchone()
        return source_knowledge.embed(index["embedding_model"], [request])[0] if index else None
    except (source_knowledge.KnowledgeError, DatabaseError, httpx.HTTPError, KeyError, TypeError, ValueError):
        return None


# Same prompt and parsing as scripts/knowledge_retrieval/llm_file_pick.py, which measured the pick.
LLM_PICK_MAX = 20
LLM_PICK_MAX_TOKENS = 8_000
LLM_PICK_TIMEOUT_SECONDS = 20
LLM_PICK_SYSTEM = ("너는 이 저장소를 맡은 개발자다. 기획 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 기존 파일을 파일 목록에서 고른다. "
                   "파일 내용은 볼 수 없으니 경로로 판단한다.")
LLM_PICK_USER = """기획 요청:
{request}

저장소 파일 목록({count}개):
{files}

이 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 기존 파일을 중요한 순서로 최대 {max_picks}개 골라라.
목록에 있는 경로를 그대로 쓰고, 다음 JSON 한 개로만 답하라: {{"paths": ["경로", ...]}}"""
LLM_PICKS = {}  # (snapshot, request digest, provider, model) -> picks; project creation reuses its preview's pick
MAX_LLM_PICKS = 256
LLM_PICK_LOCK = threading.Lock()


def parse_picks(text, files):
    """Listed paths the model picked, first occurrence only, at most LLM_PICK_MAX; ValueError on malformed JSON."""
    data = json.loads(text)
    paths = data.get("paths") if isinstance(data, dict) else None
    if not isinstance(paths, list):
        raise ValueError("no paths list")
    allowed = set(files)
    return [path for path in dict.fromkeys(p for p in paths if isinstance(p, str)) if path in allowed][:LLM_PICK_MAX]


def planning_picks(snapshot_id, request, call=True):
    """The LLM's pick from the snapshot's analyzed paths, made before a locking transaction starts; None: no pick.

    Picks vary between calls, so they are kept per snapshot, request and model: a later call (call=False only
    reads) gets the evidence the preview showed. Live mode with hybrid retrieval only; any failure means no pick."""
    s = settings()
    if not (s.ai_mode == "live" and s.source_llm_pick and s.source_hybrid_retrieval and snapshot_id):
        return None
    key = (str(snapshot_id), hashlib.sha256(request.encode()).hexdigest(), s.llm_provider, s.model)
    with LLM_PICK_LOCK:
        if key in LLM_PICKS or not call:
            return LLM_PICKS.get(key)
    from . import generation
    try:
        with connect() as c:
            row = c.execute("SELECT analysis->'manifest' AS manifest FROM studio_code_snapshots WHERE id=%s",
                            (snapshot_id,)).fetchone()
        files = sorted(entry["path"] for entry in row["manifest"])
        user = LLM_PICK_USER.format(request=request, count=len(files), files="\n".join(files), max_picks=LLM_PICK_MAX)
        picks = parse_picks(generation.json_completion(LLM_PICK_SYSTEM, user, LLM_PICK_MAX_TOKENS,
                                                       LLM_PICK_TIMEOUT_SECONDS), files)
    except (DatabaseError, httpx.HTTPError, AttributeError, LookupError, TypeError, ValueError) as error:
        log.warning("planning_llm_pick_failed type=%s", type(error).__name__)  # retrieval goes on without a pick
        return None
    with LLM_PICK_LOCK:
        LLM_PICKS[key] = picks
        while len(LLM_PICKS) > MAX_LLM_PICKS:
            LLM_PICKS.pop(next(iter(LLM_PICKS)), None)
    return picks


# Content rerank: the same candidates, skeleton, prompt, parsing and fill that scripts/knowledge_retrieval/content_rerank.py
# measured as rerank_fill (docs/retrieval-content-rerank-results-2026-12-08.md); the script imports these.
RERANK_CANDIDATES = 30
RERANK_SKELETON_CHARS = 1200  # per file
RERANK_LINE_CHARS = 160
RERANK_IMPORT_LINES = 6
RERANK_MAX_TOKENS = 8_000
RERANK_TIMEOUT_SECONDS = 15  # measured 4.8 s mean, 5.6 s p90, 8.0 s max over 476 calls; a slower call keeps the fused order
RERANK_SYSTEM = ("너는 이 저장소를 맡은 개발자다. 기획 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 기존 파일이 앞에 오도록 "
                 "후보 파일의 순위를 다시 매긴다. 각 후보는 경로와 파일 골격(주석 첫 줄, import 일부, 클래스·함수·필드 선언 등 일부 줄)만 보인다.")
RERANK_USER = """기획 요청:
{request}

후보 파일 {count}개(현재 검색 순위 순서):

{candidates}

후보 전체를 이 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 순서로 다시 정렬하라.
후보 경로를 그대로 한 번씩 모두 쓰고, 다음 JSON 한 개로만 답하라: {{"paths": ["경로", ...]}}"""
SKELETON_IMPORT = re.compile(r"^(import\b|from\s+\S+\s+import\b|package\b|using\b|#include\b|(const|let|var)\s+.*=\s*require\()")
SKELETON_DECLARATION = re.compile(
    r"^(export\b|(abstract\s+|final\s+|static\s+)*(public|protected|private)\b|(abstract\s+|final\s+)?(class|interface|enum|record)\s+\w"
    r"|(async\s+)?(function|def)\s+\w|type\s+\w+\s*=|@(RestController|Controller|Service|Repository|Entity|Component|Mapper|Configuration)\b"
    r"|@\w+\(|<\w+[^>]*\b(id|namespace)=\")")
SKELETON_METHOD = re.compile(r"^(async\s+)?(?!(if|for|while|switch|catch|return|else|do|try|new|await)\b)[A-Za-z_$][\w$]*\s*(<[^>]*>)?\([^;]*\)\s*(:\s*[^={;]+)?\{\s*$")
SKELETON_TOP_BINDING = re.compile(r"^(const|let|var)\s+[A-Za-z_$][\w$]*")
SKELETON_COMMENT = re.compile(r"^(/\*\*?|\*|//+|#+|<!--|\"\"\"|''')\s*")
RERANKS = {}  # (snapshot, request digest, provider, model) -> (candidates, ranking); creation reuses its preview's rerank
MAX_RERANKS = 256
RERANK_LOCK = threading.Lock()


def rerank_candidates(order, files, n=RERANK_CANDIDATES):
    """The first n analysed, non-rule paths of a fused order: the files the evidence bundle can take."""
    return [path for path in order if path in files and PurePosixPath(path.lower()).name not in RULE_FILES][:n]


def skeleton(text, cap=RERANK_SKELETON_CHARS):
    """Language-agnostic line pick: the first comment, the first imports, declaration-like lines in file order.
    Lines matching SECRET are dropped."""
    comment, imports, declarations = None, [], []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or SECRET.search(line):
            continue
        line = line[:RERANK_LINE_CHARS]
        if comment is None and SKELETON_COMMENT.match(line):
            body = SKELETON_COMMENT.sub("", line).strip(" */-")
            if len(re.findall(r"\w", body)) >= 3 and not re.search(r"[{};]", body):
                comment = line
                continue
        if SKELETON_IMPORT.match(line):
            imports.append(line)
        elif SKELETON_DECLARATION.match(line) or SKELETON_METHOD.match(line) or (raw[:1] not in (" ", "\t") and SKELETON_TOP_BINDING.match(line)):
            declarations.append(line)
    lines = ([comment] if comment else []) + imports[:RERANK_IMPORT_LINES] + declarations
    if not declarations:  # config or style files: the first non-empty lines
        lines = [l.strip()[:RERANK_LINE_CHARS] for l in text.splitlines() if l.strip() and not SECRET.search(l)][:20]
    out, size = [], 0
    for line in lines:
        if size + len(line) + 1 > cap:
            out.append("…")
            break
        out.append(line)
        size += len(line) + 1
    return "\n".join(out)


def rerank_prompt(request, items):
    """items: [(path, skeleton)] in the fused order."""
    blocks = "\n\n".join(f"### {i}. {path}\n~~~\n{body}\n~~~" for i, (path, body) in enumerate(items, 1))
    return RERANK_USER.format(request=request, count=len(items), candidates=blocks)


def parse_ranking(text, candidates):
    """Candidates in the model's order, first occurrence only; other paths are dropped. ValueError on malformed JSON."""
    data = json.loads(text)
    paths = data.get("paths") if isinstance(data, dict) else None
    if not isinstance(paths, list):
        raise ValueError("no paths list")
    allowed = set(candidates)
    return [path for path in dict.fromkeys(p for p in paths if isinstance(p, str)) if path in allowed]


def full_ranking(ranking, candidates):
    """The model's order, then the candidates it left out in their fused order."""
    return [*ranking, *(path for path in candidates if path not in ranking)]


def planning_rerank(snapshot, request, candidates, call=True):
    """The model's order of the candidates judged on their paths and skeletons; None keeps the fused order.

    Rankings vary between calls, so each is kept per snapshot, request and model with the candidates it ranked:
    call=False only reads, and a ranking of other candidates is never reused. Live mode only; any failure
    means no rerank."""
    s = settings()
    if not (s.ai_mode == "live" and s.source_content_rerank and candidates):
        return None
    key = (str(snapshot["id"]), hashlib.sha256(request.encode()).hexdigest(), s.llm_provider, s.model)
    with RERANK_LOCK:
        cached = RERANKS.get(key)
    if cached and cached[0] == candidates:
        return cached[1]
    if not call:
        return None
    from . import generation
    files = snapshot["analysis"]["files"]
    try:
        user = rerank_prompt(request, [(path, skeleton(files[path])) for path in candidates])
        text = generation.json_completion(RERANK_SYSTEM, user, RERANK_MAX_TOKENS, RERANK_TIMEOUT_SECONDS)
        ranking = full_ranking(parse_ranking(text, candidates), candidates)
    except (httpx.HTTPError, AttributeError, LookupError, TypeError, ValueError) as error:
        log.warning("planning_content_rerank_failed type=%s", type(error).__name__)  # the fused order stays
        return None
    with RERANK_LOCK:
        cached = RERANKS.get(key)
        if cached and cached[0] == candidates:  # a concurrent call stored first: keep one ranking per key
            return cached[1]
        RERANKS[key] = (list(candidates), ranking)
        while len(RERANKS) > MAX_RERANKS:
            RERANKS.pop(next(iter(RERANKS)), None)
    return ranking


def cached_rerank(request):
    """planning_context's rerank argument that only reads the cache: project creation inside its lock."""
    return lambda snapshot, candidates, finish=None: planning_rerank(snapshot, request, candidates, call=False)


def reranked(compute, request):
    """compute(rerank) runs planning_context in its own connection and returns its result. When the candidates it
    met have no cached ranking, the model is called after that connection closed and the evidence is finished
    again in memory with the new order (hybrid_evidence's finish): the rerank changes only the evidence order, so
    the snapshot read, index lookup and vector search of the first pass are not repeated. A stand-in compute that
    hands over no finish runs once more."""
    seen = {}

    def rerank(snapshot, candidates, finish=None):
        seen.update(snapshot=snapshot, candidates=candidates, finish=finish,
                    ranking=planning_rerank(snapshot, request, candidates, call=False))
        return seen["ranking"]

    result = compute(rerank)
    if seen and seen["ranking"] is None:
        ranking = planning_rerank(seen["snapshot"], request, seen["candidates"])
        if ranking is not None:  # the cached ranking: planning_rerank keeps the first one stored for the key
            result = {**result, "evidence": seen["finish"](ranking)} if seen["finish"] else compute(rerank)
    return result


def hybrid_evidence(snapshot, chunks, seed_paths, request, index, c, vector=EMBED, picks=None, rerank=None):
    """Keyword + pgvector + weighted two-hop graph ranks fused by RRF; rule files get a separate share."""
    rule = {path for path, *_ in chunks if PurePosixPath(path.lower()).name in RULE_FILES}
    keyword = [path for path in sorted(seed_paths, key=lambda path: (-seed_paths[path], path)) if path not in rule]
    hits, retrieval = {}, "keyword"
    if index:
        retrieval = "keyword_graph"
        if settings().source_embedding_url and vector is not None:
            try:
                if vector is EMBED:
                    vector = source_knowledge.embed(index["embedding_model"], [request])[0]
                with c.transaction():
                    hits = source_knowledge.vector_paths(c, snapshot["id"], vector, RULE_FILES)
            except (source_knowledge.KnowledgeError, DatabaseError, httpx.HTTPError, KeyError, TypeError, ValueError):
                hits = {}
    files = {path for path, *_ in chunks}
    semantic = [path for path in hits if path in files and path not in rule]
    if semantic:  # without a code candidate the evidence is keyword_graph, whatever the vector search returned
        retrieval = "hybrid"
    voting = keyword if FUSE_KEYWORD else []
    keyword_weight = KEYWORD_WEIGHT if semantic else 1  # only the hybrid mix was tuned; keyword_graph keeps the full vote
    # The LLM pick votes last in both fusions, as simulated, and only in the hybrid mix it was measured on.
    pick = [picks] if semantic and picks else []
    pick_weight = [LLM_PICK_WEIGHT] * len(pick)
    if semantic:
        log.info("planning_hybrid_retrieval llm_pick=%s", bool(pick))
    ranked = fuse(voting, semantic, *pick, weights=[keyword_weight, 1, *pick_weight])
    graph = []
    if index:
        seeds = {path: 1 / (rank + 1) for rank, path in enumerate(ranked[:8])}
        reach = source_knowledge.expand(index.get("graph"), seeds, links=index.get("links"))
        graph = [path for path in sorted(reach, key=lambda path: (-reach[path], path))
                 if path in files and path not in rule]
        ranked = fuse(voting, semantic, graph, *pick, weights=[keyword_weight, 1, GRAPH_WEIGHT, *pick_weight])
    # Within a file: the window holding the best vector chunk, then keyword matches, then file order.
    lines_before = {}
    for path, offset in hits.items():
        if path in files:
            content = snapshot["analysis"]["files"][path]
            lines_before[path] = content[:offset].count("\n") // 16 * 16
    # Tests follow production code unless the request asks about tests.
    demote = DEMOTE_TESTS and not TEST_REQUEST.search(request)
    first = {}
    for chunk in chunks:  # each rule file's first usable window (an empty or oversized top window is skipped)
        if chunk[0] in rule:
            first.setdefault(chunk[0], chunk)
    rules = sorted(first.values(), key=lambda chunk: (-chunk[4], chunk[0].count("/"), chunk[0]))[:MAX_RULE_FILES]
    reserved, reserved_bytes = take_evidence(snapshot, [chunk[:4] for chunk in rules])

    def finish(ranking):
        """The evidence with the rerank order (None: the fused order) leading; reranked calls it again in memory
        once the model answered, so no snapshot read, index lookup or vector search repeats."""
        if semantic and rerank:
            log.info("planning_content_rerank applied=%s", bool(ranking))
        final = [*ranking, *(path for path in ranked if path not in set(ranking))] if ranking else ranked
        order = {path: rank for rank, path in enumerate(final)}

        def rank(chunk):
            path, offset, _, _, score = chunk
            return (demote and is_test(path), order.get(path, len(order)), lines_before.get(path) != offset,
                    -score, offset, path)
        ordered = sorted((chunk for chunk in chunks if chunk[0] not in rule), key=rank)
        evidence, _ = take_evidence(snapshot, [chunk[:4] for chunk in ordered],
                                    MAX_MODEL_BYTES - reserved_bytes, 40 - len(reserved))
        # Rule files are always-on project context, so they follow the ranked evidence instead of competing.
        return evidence + reserved

    ranking = None
    if semantic and rerank:  # the model's order of the final fusion's first candidates, then the rest as fused
        ranking = rerank(snapshot, rerank_candidates(ranked, snapshot["analysis"]["files"], RERANK_CANDIDATES), finish)
    return finish(ranking), retrieval


SECRET_EXCERPTS = {}  # snapshot -> (path, offset) of excerpts the SECRET filter drops; the scan is request independent
MAX_SECRET_SNAPSHOTS = 64
SECRET_LOCK = threading.Lock()  # requests run in threads: lookup, store and eviction happen under it


def secret_key(snapshot):
    """Identity of a snapshot's file contents (id, digests and sizes); None without an id: no caching."""
    analysis = snapshot["analysis"]
    if not snapshot.get("id"):
        return None
    return str(snapshot["id"]), tuple((entry["path"], entry["sha256"], len(analysis["files"][entry["path"]]))
                                      for entry in analysis["manifest"])


def planning_context(source, snapshot, request, c=None, vector=EMBED, picks=None, rerank=None):
    """Select bounded evidence deterministically; commit content never executes.

    vector: EMBED embeds the request here; a precomputed vector or None (no vector search) avoids
    calling the embedding server inside a caller's locking transaction. picks: the LLM file pick from
    planning_picks (snapshot paths only), never computed here. rerank(snapshot, candidates): the content rerank's
    order (planning_rerank through reranked or cached_rerank) or None, asked only in the hybrid mix."""
    analysis = snapshot["analysis"]
    hybrid = settings().source_hybrid_retrieval
    words = {word.casefold() for word in re.findall(r"[\w]+", request) if len(word) >= 2}
    ranked = []
    chunks = []
    seed_paths = {}
    secrets_key = secret_key(snapshot)
    with SECRET_LOCK:
        known_secrets = SECRET_EXCERPTS.get(secrets_key)
    found_secrets = set()
    for entry in analysis["manifest"]:
        path = entry["path"]
        lines = analysis["files"][path].split("\n")
        rule = PurePosixPath(path.lower()).name in RULE_FILES
        folded_path = path.casefold()
        path_score = sum(word in folded_path for word in words)
        for offset in range(0, len(lines), 16):
            quote = "\n".join(lines[offset:offset + 16])
            if not quote.strip() or len(quote.encode()) > 3000:
                continue
            if known_secrets is None and SECRET.search(quote):
                found_secrets.add((path, offset))
            if (path, offset) in (known_secrets if known_secrets is not None else found_secrets):
                continue
            folded = quote.casefold()
            score = path_score * 4 + sum(word in folded for word in words)
            if score:
                seed_paths[path] = max(score, seed_paths.get(path, 0))
            chunks.append((path, offset, quote, entry["sha256"], score))
            if rule and offset == 0:
                score += 100
            ranked.append((-score, offset, path, quote, entry["sha256"]))
    if known_secrets is None and secrets_key:
        with SECRET_LOCK:
            SECRET_EXCERPTS[secrets_key] = found_secrets
            while len(SECRET_EXCERPTS) > MAX_SECRET_SNAPSHOTS:
                SECRET_EXCERPTS.pop(next(iter(SECRET_EXCERPTS)), None)
    index = None
    if c is not None and analysis.get("knowledge_status") == "ready" and (seed_paths or hybrid):
        with c.transaction():
            available = c.execute("SELECT to_regclass('public.studio_source_knowledge') IS NOT NULL AS present").fetchone()
            derived = source_knowledge.cached_derived(snapshot["id"]) if hybrid else None
            columns = "embedding_model" if derived else "graph, embedding_model"  # one read, graph only on a cache miss
            index = c.execute(f"SELECT {columns} FROM studio_source_knowledge WHERE snapshot_id=%s",
                              (snapshot["id"],)).fetchone() if available["present"] else None
            if index and hybrid:
                derived = derived or source_knowledge.derive(snapshot["id"], index["graph"])
                index = {"embedding_model": index["embedding_model"], "links": derived[0], "modules": derived[1]}
    modules = None
    if hybrid:
        evidence, retrieval = hybrid_evidence(snapshot, chunks, seed_paths, request, index, c, vector, picks, rerank)
        modules = index["modules"] if index else None
    else:
        retrieval = "keyword"
        if index:
            retrieval = "keyword_graph"
            seeds = sorted(seed_paths, key=lambda path: (-seed_paths[path], path))[:8]
            neighbors = set(source_knowledge.related_paths(index["graph"], seeds)) - set(seeds)
            ranked = [(score - (2 if path in neighbors else 0), offset, path, quote, digest)
                      for score, offset, path, quote, digest in ranked]
        evidence, _ = take_evidence(snapshot, [(path, offset, quote, digest)
                                               for _, offset, path, quote, digest in sorted(ranked)])
    context = {
        "source_id": str(source["id"]), "snapshot_id": str(snapshot["id"]),
        "name": source["name"], "repository": source["repository"], "ref": source["ref"],
        "commit_sha": snapshot["commit_sha"], "analysis_version": snapshot["analysis_version"],
        "files_analyzed": len(analysis["manifest"]), "excluded": analysis["excluded"],
        "analysis_paths": source.get("analysis_paths", []),
        "evidence": evidence, "retrieval": retrieval,
    }
    if modules:
        context["modules"] = modules
    return context
