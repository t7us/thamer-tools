# Thamer Tools

Small, dependency-free command-line tools for developers and security folks, by [Thamer (t7us)](https://github.com/t7us).
Everything needs only Python 3.8+ and works on projects written in **any language** (Python, JavaScript, Go, Rust, ...).

| Tool | What it does |
|---|---|
| [`secretscan`](secretscan/secretscan.py) | Finds leaked API keys, tokens and private keys in a codebase |
| [`codestats`](codestats/codestats.py) | Counts files and lines of code per language |

## Usage

```bash
# Scan a project for leaked secrets
python secretscan/secretscan.py path/to/project
python secretscan/secretscan.py . --json     # machine-readable
python secretscan/secretscan.py . --fail     # exit code 1 if found (CI)

# Lines of code per language
python codestats/codestats.py path/to/project
```

## Use secretscan in GitHub Actions

```yaml
- uses: actions/checkout@v4
- run: python secretscan/secretscan.py . --fail
```

## Contributing

Add new detection patterns in `PATTERNS` (secretscan) or languages in `LANGS` (codestats) and open a pull request.

## License

MIT
