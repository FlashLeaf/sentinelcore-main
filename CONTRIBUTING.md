# Contributing to SentinelCore

Thank you for your interest in contributing to SentinelCore! This document provides guidelines for contributing to the project.

## 🤝 How to Contribute

### Reporting Bugs

If you find a bug, please create an issue with:
- Clear description of the bug
- Steps to reproduce
- Expected vs actual behavior
- Your environment (OS, Python version, etc.)

### Suggesting Enhancements

We welcome enhancement suggestions! Please create an issue with:
- Clear description of the enhancement
- Use case and motivation
- Proposed implementation (if any)

### Pull Requests

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Add tests for new functionality
5. Ensure all tests pass (`pytest tests/`)
6. Commit your changes (`git commit -m 'Add amazing feature'`)
7. Push to the branch (`git push origin feature/amazing-feature`)
8. Open a Pull Request

### Working with Claude Code

The `agent-team` skill (`/agent-team` in Claude Code) builds a change with a team of
agents: a lead splits the work, workers build it test-first, and a reviewer, a checker
and a monitor who did not write it verify it. See [docs/agent-team.md](docs/agent-team.md).

## 📝 Code Style

- Follow PEP 8 for Python code
- Use type hints
- Add docstrings for functions and classes
- Keep functions focused and small
- Write meaningful commit messages

## 🧪 Testing

- Add unit tests for new functionality
- Ensure all tests pass before submitting PR
- Aim for >80% code coverage

## 📚 Documentation

- Update README.md if adding new features
- Add docstrings to new functions/classes
- Update relevant documentation in `docs/`

## 🔐 Security

If you discover a security vulnerability, please email [your-email] instead of creating a public issue.

## 📄 License

By contributing, you agree that your contributions will be licensed under the MIT License.

## ❓ Questions?

Feel free to create an issue for any questions about contributing!
