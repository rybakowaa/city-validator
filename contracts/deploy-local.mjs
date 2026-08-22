import { readFile } from "node:fs/promises";
import { ContractFactory, JsonRpcProvider, Wallet } from "ethers";

const rpcUrl = process.env.EVM_RPC_URL || "http://anvil:8545";
const privateKey = process.env.EVM_PRIVATE_KEY;
const expectedAddress = (process.env.EVM_CONTRACT_ADDRESS || "0x5FbDB2315678afecb367f032d93F642f64180aa3").toLowerCase();
if (!privateKey) throw new Error("EVM_PRIVATE_KEY is required");

const provider = new JsonRpcProvider(rpcUrl);
for (let attempt = 0; attempt < 30; attempt += 1) {
  try { await provider.getBlockNumber(); break; } catch { await new Promise((resolve) => setTimeout(resolve, 1000)); }
}

if ((await provider.getCode(expectedAddress)) !== "0x") {
  process.stdout.write(`IncidentAnchor already deployed at ${expectedAddress}\n`);
  process.exit(0);
}

const abi = JSON.parse(await readFile("build/IncidentAnchor_sol_IncidentAnchor.abi", "utf8"));
const bytecode = `0x${await readFile("build/IncidentAnchor_sol_IncidentAnchor.bin", "utf8")}`;
const contract = await new ContractFactory(abi, bytecode, new Wallet(privateKey, provider)).deploy();
await contract.waitForDeployment();
const address = (await contract.getAddress()).toLowerCase();
if (address !== expectedAddress) throw new Error(`unexpected deployment address ${address}, expected ${expectedAddress}`);
process.stdout.write(`IncidentAnchor deployed at ${address}\n`);
