# Gitea Student Activity Report

A Python script that generates activity reports for students using a
self-hosted Gitea instance.

The tool analyzes each student's repositories and Pull Requests to produce a
Markdown report summarizing their work over a configurable period of time.

## Features

* Generate a report for a single user or for all users.
* Count commits made during the selected time window.
* Ignore commits authored by the instructor (useful when students work from
  forks or starter repositories).
* Show, for each repository:
  * Number of commits
  * Lines added and removed
  * Commit list (date, SHA, message, diff statistics)
* List Pull Requests created by the student.
* When reporting for all students, it generates an `index.md` file with a
  summary of all students.

## Requirements

* Python 3.8 or newer
* A self-hosted Gitea instance using SQLite
* Access to:
  * the Gitea SQLite database
  * the Git repositories stored on disk

No external Python packages are required.

## Configuration

Create a `.env` file in the same directory as the script.

Example:

```ini
GITEA_DB=/path/to/gitea/data/gitea/gitea.db
REPOS_BASE=/path/to/gitea/data/git/repositories

TEACHER_EMAILS=jirafales@example.com,longaniza@example.com
TEACHER_NAMES=Profesor Jirafales,Maistro Longaniza

DAYS_DEFAULT=90
```

`TEACHER_EMAILS` and `TEACHER_NAMES` are used to ignore commits authored by the
instructor, preventing starter code or exercise templates from being counted as
student work.

## Usage

Generate a report for a single user:

```bash
python activity-report.py --user <username> --days 90
```

Generate reports for all users:

```bash
python activity-report.py --all --days 90
```

Reports are written to the output directory as Markdown files.

Example:

```text
reports/
├── index.md
├── chavo.md
├── chilindrina.md
└── godines.md
```

## Report Contents

Each user report includes:

* Summary
  * Total commits
  * Lines added / removed
  * Number of Pull Requests
  * Date of the last non-ignored commit
* Repository-by-repository activity
  * Commit statistics
  * Detailed commit list
* Pull Request list

The `index.md` file contains a summary table for all users, making it easy to
identify recent activity across the course. 

## Typical Use Case

This tool was originally designed for programming courses where:

* each student owns their own Gitea repositories;
* assignments are distributed as starter repositories or forks;
* students submit their work through Pull Requests.

Ignoring instructor-authored commits allows the report to focus on each student's actual contributions.


## License

GPLv3 License. See `LICENSE`.
