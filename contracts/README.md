# IncidentAnchor

`IncidentAnchor.sol` stores only Merkle roots and timestamps. Images, user votes and personal data remain off-chain.

```bash
npm install
npm run build
```

Docker Compose deploys the contract to Anvil and starts an HTTP relayer. Audit batches therefore receive real local EVM transaction hashes. The configured private key is Anvil's public, deterministic development key and must never be used on any public network.

```bash
npm run deploy:local
npm run relayer
```

Before using an EVM L2, deploy the contract with a funded production signer, keep that signer in a secret manager and point the backend at an authenticated relayer.
