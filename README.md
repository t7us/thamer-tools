# Thamer Tools

Small, dependency-free command-line tools for developers and security folks, by [Thamer (t7us)](https://github.com/t7us).
Everything needs only Python 3.8+ and works on projects written in **any language** (Python, JavaScript, Go, Rust, ...).

| Tool | What it does |
|---|---|
| [`secretscan`](secretscan.py) | Finds leaked API keys, tokens and private keys in a codebase |
| [`codestats`](codestats.py) | Counts files and lines of code per language |
| [`portscan`](portscan.py) | Fast multi-threaded TCP port scanner (use only on hosts you own or are authorized to test) |
| [`hashtool`](hashtool.py) | Hash files, verify checksums, and detect changed files in a folder |
| [`todofind`](todofind.py) | Lists TODO / FIXME / HACK notes across a project |
| [`saqil`](saqil/) | Self-hosted web studio for video and image enhancement (needs FFmpeg) |

## Usage

```bash
# Scan a project for leaked secrets
python secretscan.py path/to/project
python secretscan.py . --json     # machine-readable
python secretscan.py . --fail     # exit code 1 if found (CI)

# Lines of code per language
python codestats.py path/to/project

# Scan open ports (only on your own machines)
python portscan.py 127.0.0.1 -p 1-1024

# File integrity
python hashtool.py hash file.zip
python hashtool.py verify file.zip <sha256>
python hashtool.py snapshot ./project -o manifest.json
python hashtool.py diff ./project manifest.json

# Find TODO notes
python todofind.py path/to/project
```

## Use secretscan in GitHub Actions

```yaml
- uses: actions/checkout@v4
- run: python secretscan.py . --fail
```

## Contributing

Add new detection patterns in `PATTERNS` (secretscan) or languages in `LANGS` (codestats) and open a pull request.

## License

MIT

