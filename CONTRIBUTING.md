# Contributing

Thanks for working on Carbon Ledger. This repo spans Solidity, Python ML, TypeScript relayer code, and a React dApp, so small focused changes are easiest to review.

## Development Setup

```bash
npm install
cd relayer && npm install && cd ..
cd frontend && npm install && cd ..
pip install -r ml/requirements.txt
```

Optional live providers:

- `ollama pull qwen2.5:3b` for document extraction.
- `earthengine authenticate` and `earthengine set_project <id>` for live satellite observations.

## Checks

Run the checks that match your change:

```bash
npm run compile
npm test
cd frontend && npm run build
python -m pytest ml/tests
```

Live-provider tests may skip unless Earth Engine, Ollama, or trained local model artifacts are available.

## Contribution Guidelines

- Keep protocol changes explicit and covered by Hardhat tests.
- Keep reconciliation changes covered by Python tests and a short explanation of threshold behavior.
- Do not commit secrets, local `.env` files, model weights, raw datasets, or generated caches.
- Prefer deterministic mock providers for CI-facing tests.
- Document any new contract address export or ABI generation step.
- Keep public docs honest about research-prototype limitations.

## Pull Request Checklist

- [ ] The change has a clear scope.
- [ ] Relevant tests or builds pass locally.
- [ ] New public behavior is documented.
- [ ] Large data/model artifacts are excluded or replaced with reproducible instructions.
- [ ] No secrets or private keys are committed, except deterministic local Hardhat demo keys in example files.
