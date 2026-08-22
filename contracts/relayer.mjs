import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { Contract, JsonRpcProvider, Wallet } from "ethers";

const rpcUrl = process.env.EVM_RPC_URL || "http://anvil:8545";
const privateKey = process.env.EVM_PRIVATE_KEY;
const contractAddress = process.env.EVM_CONTRACT_ADDRESS || "0x5FbDB2315678afecb367f032d93F642f64180aa3";
const port = Number(process.env.PORT || 8787);
if (!privateKey) throw new Error("EVM_PRIVATE_KEY is required");
const abi = JSON.parse(await readFile("build/IncidentAnchor_sol_IncidentAnchor.abi", "utf8"));
const provider = new JsonRpcProvider(rpcUrl);
const contract = new Contract(contractAddress, abi, new Wallet(privateKey, provider));

function respond(response, status, payload) {
  response.writeHead(status, { "content-type": "application/json" });
  response.end(JSON.stringify(payload));
}

createServer(async (request, response) => {
  if (request.method === "GET" && request.url === "/health") {
    try {
      const code = await provider.getCode(contractAddress);
      return respond(response, code === "0x" ? 503 : 200, { status: code === "0x" ? "contract_missing" : "ok", contract: contractAddress });
    } catch (error) { return respond(response, 503, { status: "error", detail: String(error) }); }
  }
  if (request.method !== "POST" || request.url !== "/anchor") return respond(response, 404, { detail: "not found" });
  let raw = "";
  request.on("data", (chunk) => { raw += chunk; });
  request.on("end", async () => {
    try {
      const payload = JSON.parse(raw);
      if (payload.contract.toLowerCase() !== contractAddress.toLowerCase() || payload.method !== "anchorIncidentBatch") throw new Error("unsupported contract call");
      if (!/^0x[0-9a-fA-F]{64}$/.test(payload.merkle_root)) throw new Error("invalid Merkle root");
      const transaction = await contract.anchorIncidentBatch(payload.merkle_root, BigInt(payload.incident_count));
      const receipt = await transaction.wait();
      return respond(response, 200, { transaction_hash: receipt.hash, block_number: receipt.blockNumber });
    } catch (error) { return respond(response, 400, { detail: String(error) }); }
  });
}).listen(port, "0.0.0.0", () => process.stdout.write(`relayer listening on ${port}\n`));
