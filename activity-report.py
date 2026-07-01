#!/usr/bin/env python3
import argparse
import sqlite3
import subprocess
import os
from pathlib import Path
from datetime import datetime, timedelta

# =========================
# CONFIG
# =========================

import os

def load_env(path=".env"):
    if not Path(path).exists():
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ[key.strip()] = value.strip()

def parse_list(env_value):
    if not env_value:
        return set()
    return {x.strip().lower() for x in env_value.split(",")}

load_env()
GITEA_DB = Path(os.getenv("GITEA_DB"))
REPOS_BASE = Path(os.getenv("REPOS_BASE"))
TEACHER_EMAILS = parse_list(os.getenv("TEACHER_EMAILS"))
TEACHER_NAMES = parse_list(os.getenv("TEACHER_NAMES"))

# =========================
# ARGUMENTS
# =========================

def parse_args():
    parser = argparse.ArgumentParser(description="Gitea activity report")
    parser.add_argument("--days", type=int, default=None, help="ventana de días")
    parser.add_argument("--output", default=None, help="archivo markdown de salida")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument( "--user", help="Usuario de Gitea")
    group.add_argument("--all", action="store_true", help="Generar reportes para todos los usuarios")
    return parser.parse_args()


# =========================
# SQLITE
# =========================

def get_user_repos(db_path, username):
    """
    Devuelve repositorios donde el usuario es owner.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    query = """
    SELECT
        repository.name AS repo_name,
        repository.owner_name AS owner_name,
        repository.created_unix
    FROM repository
    WHERE lower(repository.owner_name) = lower(?)
    ORDER BY repository.created_unix DESC
    """

    cur.execute(query, (username,))
    rows = cur.fetchall()
    conn.close()

    repos = []
    for r in rows:
        path = find_repo_path(r["owner_name"], r["repo_name"])
        repos.append({
            "owner": r["owner_name"],
            "name": r["repo_name"],
            "created": r["created_unix"],
            "path": path
        })

    return repos

def get_user_prs(db_path, username):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    query = """
    SELECT
        issue."index" AS pr_number,
        issue.name AS title,
        issue.created_unix,
        issue.closed_unix,
        issue.is_closed,
        issue.is_pull,
        repository.name AS repo_name,
        repository.owner_name AS owner_name
    FROM issue
    JOIN repository ON repository.id = issue.repo_id
    JOIN user ON user.id = issue.poster_id
    WHERE lower(user.lower_name) = lower(?)
      AND issue.is_pull = 1
    ORDER BY issue.created_unix DESC
    """
    cur.execute(query, (username,))
    rows = cur.fetchall()
    conn.close()

    prs = []
    for r in rows:
        prs.append({
            "number": r["pr_number"],
            "title": r["title"],
            "repo": f"{r['owner_name']}/{r['repo_name']}",
            "created": datetime.fromtimestamp(r["created_unix"]),
            "closed": datetime.fromtimestamp(r["closed_unix"]) if r["closed_unix"] else None,
            "state": "closed" if r["is_closed"] else "open"
        })
    return prs

def get_all_users(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("""
        SELECT id, lower_name
        FROM user
        WHERE type = 0
        ORDER BY lower_name
    """)
    users = cur.fetchall()
    conn.close()
    return [u["lower_name"] for u in users]

# =========================
# GIT HELPERS
# =========================

def run_git(repo_path, since_days):

    since_date = (datetime.now() - timedelta(days=since_days)).strftime("%Y-%m-%d")

    cmd = [
        "git",
        "--git-dir", str(repo_path),
        "log",
        f"--since={since_date}",
        "--date=iso",
        "--pretty=format:COMMIT|%H|%ad|%ae|%an|%s",
        "--numstat"
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        return ""

    return result.stdout

def parse_git_log(text):
    commits = []
    current = None

    for line in text.splitlines():
        line = line.rstrip()
        if not line:
            continue
        if line.startswith("COMMIT|"):
            if current:
                commits.append(current)
            _, sha, fecha, email, author, msg = line.split("|", 5)
            current = {
                "sha": sha[:8],
                "date": fecha,
                "email": email,
                "author": author,
                "message": msg,
                "plus": 0,
                "minus": 0,
            }
            continue

        if current is None:
            continue

        parts = line.split("\t")

        if len(parts) != 3:
            continue

        plus, minus, _ = parts

        if plus != "-":
            current["plus"] += int(plus)

        if minus != "-":
            current["minus"] += int(minus)

    if current:
        commits.append(current)

    return commits

def filtrar_commits(commits):
    resultado = []
    ignorados = 0
    for c in commits:
        if c["email"].lower() in TEACHER_EMAILS or c["author"].lower() in TEACHER_NAMES:
            ignorados += 1
        else:
        	resultado.append(c)
    return resultado, ignorados

def find_repo_path(owner, repo_name):
    pattern = f"{repo_name}.git".lower()
    owner_path = REPOS_BASE / owner
    if not owner_path.exists():
        return None

    for p in owner_path.glob("*.git"):
        if p.name.lower() == pattern:
            return p
    return None

# =========================
# MARKDOWN
# =========================
def build_markdown(user, days, repos_data, prs, last_commit_date):
    lines = []
    lines.append(f"# Actividad de {user}")
    lines.append("")
    lines.append(f"Período: últimos {days} días")
    lines.append("")

    # =========================
    # RESUMEN
    # =========================
    total_commits = sum(r["commit_count"] for r in repos_data)
    total_plus = sum(r["plus"] for r in repos_data)
    total_minus = sum(r["minus"] for r in repos_data)
    lines.append("## Resumen")
    lines.append("")
    lines.append(f"- Commits: {total_commits}")
    lines.append(f"- Líneas: +{total_plus} / -{total_minus}")
    lines.append(f"- PRs: {len(prs)}")
    if last_commit_date:
        lines.append(f"- Último commit: {last_commit_date[:10]}")
    else:
        lines.append("- Último commit: (sin commits)")
    lines.append("")

    print("\n".join(lines))

    # =========================
    # REPOS
    # =========================
    lines.append("## Repositorios")
    lines.append("")
    for r in repos_data:
        lines.append(f"### {r['name']} Creado: ({datetime.fromtimestamp(r['created']).date()})")
        lines.append("")
        lines.append(f"- Commits: {r['commit_count']}")
        lines.append(f"- Líneas: +{r['plus']} / -{r['minus']}")
        lines.append("")
        for c in r["commits"]:
            lines.append(
                f"- `{c['date'][:10]}` "
                f"`{c['sha']}` "
                f"+{c['plus']}/-{c['minus']} — {c['message']}"
            )
        lines.append("")

    # =========================
    # PRs
    # =========================
    lines.append("## Pull Requests")
    lines.append("")
    for pr in prs:
        state = pr["state"]
        lines.append(
            f"- #{pr['number']} "
            f"[{pr['repo']}] "
            f"{pr['title']} "
            f"({state}) "
            f"- {pr['created'].strftime('%Y-%m-%d')}"
        )
    lines.append("")

    return "\n".join(lines)

# =========================
# MAIN_POR_PANTALLA
# =========================

def main_por_pantalla():
    args = parse_args()
    repos = get_user_repos(GITEA_DB, args.user)
    print()
    print(f"Usuario: {args.user}")
    print()

    for repo in repos:
        print("=" * 70)
        print(repo["name"])

        if not repo["path"] or not repo["path"].exists():
            print("No existe el repo" + str(repo['path']))
            continue

        raw = run_git(repo["path"], args.days)
        commits = parse_git_log(raw)
        commits, ignorados = filtrar_commits(commits)
        total_plus = sum(c["plus"] for c in commits)
        total_minus = sum(c["minus"] for c in commits)
        print(f"Commits: {len(commits)}")
        print(f"Ignorados: {ignorados}")
        print(f"+{total_plus}  -{total_minus}")
        print()

        for c in commits:
            print(
                f'{c["date"][:10]} '
                f'{c["sha"]} '
                f'+{c["plus"]}/-{c["minus"]} '
                f'{c["message"]}'
            )

# =========================
# MAIN
# =========================

def main():
    output_dir=Path("reports")
    output_dir.mkdir(exist_ok=True)

    args = parse_args()
    repos = None
    args.days = args.days or int(os.getenv("DEFAULT_DAYS", 90))

    if args.all:
        users = get_all_users(GITEA_DB)
    else:
        users = [args.user]
    all_index = []

    for user in users:
        repos = get_user_repos(GITEA_DB, user)
        repos_data = []
        for repo in repos:
            if not repo["path"] or not repo["path"].exists():
                continue
            raw = run_git(repo["path"], args.days)
            commits = parse_git_log(raw)
            commits, ignorados = filtrar_commits(commits)
            repos_data.append({
                "name": repo["name"],
                "created": repo["created"],
                "commits": commits,
                "commit_count": len(commits),
                "plus": sum(c["plus"] for c in commits),
                "minus": sum(c["minus"] for c in commits),
                "ignored": ignorados
            })

        all_commits = []
        for r in repos_data:
            all_commits.extend(r["commits"])
        last_commit_date = None
        if all_commits:
            last_commit_date = max(c["date"] for c in all_commits)

        prs = get_user_prs(GITEA_DB, user)
        md = build_markdown(user, args.days, repos_data, prs, last_commit_date)
        # OUTPUT
        if args.all:
            # para index global
            all_index.append({
                "user": user,
                "repos": len(repos_data),
                "commits": sum(r["commit_count"] for r in repos_data),
                "prs": len(prs),
                "last": last_commit_date or ""
            })
            output_path = output_dir / f"{user}.md"
            output_path.write_text(md, encoding="utf-8")
            print(f"Reporte generado en {output_path}")
        elif args.output:
            output_path = Path(args.output)
            output_path.write_text(md, encoding="utf-8")
            print(f"Reporte generado en {output_path}")
        elif not args.all:
            print(md)

    if args.all:
        all_index.sort(key=lambda x: x["commits"], reverse=True)

        lines = []

        lines.append("# Resumen del curso")
        lines.append("")
        lines.append("| Estudiante | Commits | Repos | PRs | Última actividad |")
        lines.append("|------------|--------:|------:|----:|------------------|")

        for r in all_index:
            last = r["last"][:10] if r["last"] else "-"
            link = r["user"] + ".html"
            lines.append(
                f"| [{r['user']}]({link}) | {r['commits']} | {r['repos']} | {r['prs']} | {last} |"
            )
        (output_dir / "index.md").write_text("\n".join(lines), encoding="utf-8")
        print(f"Reporte generado en {output_dir}/index.md")

if __name__ == "__main__":
    main()
