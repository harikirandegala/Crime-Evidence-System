const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const [admin, police, forensic, court, investigator] = await hre.ethers.getSigners();

  console.log("Deploying EvidenceRegistry with Admin:", admin.address);
  const EvidenceRegistry = await hre.ethers.getContractFactory("EvidenceRegistry");
  const registry = await EvidenceRegistry.deploy(admin.address);
  await registry.waitForDeployment();

  const contractAddress = await registry.getAddress();
  console.log("EvidenceRegistry deployed to:", contractAddress);

  // Grant permissioned roles to the 3 primary peer identities + investigator
  await (await registry.grantRole(await registry.POLICE_ROLE(), police.address)).wait();
  await (await registry.grantRole(await registry.FORENSIC_ROLE(), forensic.address)).wait();
  await (await registry.grantRole(await registry.COURT_ROLE(), court.address)).wait();
  await (await registry.grantRole(await registry.INVESTIGATOR_ROLE(), investigator.address)).wait();

  console.log("Assigned roles:");
  console.log("  DEFAULT_ADMIN_ROLE:", admin.address);
  console.log("  POLICE_ROLE:       ", police.address);
  console.log("  FORENSIC_ROLE:     ", forensic.address);
  console.log("  COURT_ROLE:        ", court.address);
  console.log("  INVESTIGATOR_ROLE: ", investigator.address);

  // Persist deployment metadata for backend & scripts
  const artifact = await hre.artifacts.readArtifact("EvidenceRegistry");
  const outDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(outDir, { recursive: true });
  const outPath = path.join(outDir, `${hre.network.name}.json`);
  fs.writeFileSync(
    outPath,
    JSON.stringify(
      {
        network: hre.network.name,
        chainId: Number((await hre.ethers.provider.getNetwork()).chainId),
        address: contractAddress,
        abi: artifact.abi,
        roles: {
          admin: admin.address,
          police: police.address,
          forensic: forensic.address,
          court: court.address,
          investigator: investigator.address,
        },
        deployedAt: new Date().toISOString(),
      },
      null,
      2,
    ),
  );
  console.log("Saved deployment artifact to:", outPath);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
