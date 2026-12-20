const { expect } = require("chai");
const { ethers } = require("hardhat");
const { anyValue } = require("@nomicfoundation/hardhat-chai-matchers/withArgs");

describe("EvidenceRegistry", function () {
  const EVIDENCE_ID = "EVD-2026-0001";
  const HASH_VALID = ethers.keccak256(ethers.toUtf8Bytes("original-cctv-bytes"));
  const HASH_WRONG = ethers.keccak256(ethers.toUtf8Bytes("tampered-cctv-bytes"));
  const META_HASH = ethers.keccak256(ethers.toUtf8Bytes('{"case_ref":"FIR-101/2026"}'));
  const STORAGE_ID = "local://evd-2026-0001.enc";
  const META_URI = "meta://evd-2026-0001";

  const Status = {
    Collected: 0n,
    Registered: 1n,
    InCustody: 2n,
    InTransit: 3n,
    UnderAnalysis: 4n,
    Verified: 5n,
    Presented: 6n,
    Archived: 7n,
    Tampered: 8n,
  };

  async function deployFixture() {
    const [admin, police, forensic, court, investigator, outsider, police2] =
      await ethers.getSigners();
    const Factory = await ethers.getContractFactory("EvidenceRegistry");
    const registry = await Factory.deploy(admin.address);
    await registry.waitForDeployment();

    await registry.connect(admin).grantRole(await registry.POLICE_ROLE(), police.address);
    await registry.connect(admin).grantRole(await registry.POLICE_ROLE(), police2.address);
    await registry.connect(admin).grantRole(await registry.FORENSIC_ROLE(), forensic.address);
    await registry.connect(admin).grantRole(await registry.COURT_ROLE(), court.address);
    await registry
      .connect(admin)
      .grantRole(await registry.INVESTIGATOR_ROLE(), investigator.address);

    return { registry, admin, police, forensic, court, investigator, outsider, police2 };
  }

  describe("Deployment & AccessControl", function () {
    it("reverts if deployed with zero admin address", async function () {
      const Factory = await ethers.getContractFactory("EvidenceRegistry");
      await expect(Factory.deploy(ethers.ZeroAddress)).to.be.revertedWithCustomError(
        Factory,
        "InvalidRecipient",
      );
    });

    it("grants and revokes roles via admin only", async function () {
      const { registry, admin, outsider } = await deployFixture();
      const policeRole = await registry.POLICE_ROLE();

      await expect(registry.connect(outsider).grantRole(policeRole, outsider.address)).to.be
        .reverted;

      await registry.connect(admin).grantRole(policeRole, outsider.address);
      expect(await registry.hasRole(policeRole, outsider.address)).to.equal(true);

      await registry.connect(admin).revokeRole(policeRole, outsider.address);
      expect(await registry.hasRole(policeRole, outsider.address)).to.equal(false);
    });
  });

  describe("registerEvidence", function () {
    it("allows Police and Investigator to register evidence and emits event", async function () {
      const { registry, police, investigator } = await deployFixture();

      await expect(
        registry
          .connect(police)
          .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "Collected"),
      )
        .to.emit(registry, "EvidenceRegistered")
        .withArgs(
          EVIDENCE_ID,
          EVIDENCE_ID,
          HASH_VALID,
          STORAGE_ID,
          META_HASH,
          police.address,
          anyValue,
        );

      const ev = await registry.getEvidence(EVIDENCE_ID);
      expect(ev.evidenceId).to.equal(EVIDENCE_ID);
      expect(ev.sha256Hash).to.equal(HASH_VALID);
      expect(ev.storageId).to.equal(STORAGE_ID);
      expect(ev.currentCustodian).to.equal(police.address);
      expect(ev.status).to.equal(Status.InCustody);

      await registry
        .connect(investigator)
        .registerEvidence("EVD-2026-0002", HASH_VALID, "local://2.enc", META_URI, META_HASH, "IO");
      expect(await registry.getEvidenceCount()).to.equal(2n);
      expect(await registry.getEvidenceIdAt(1)).to.equal("EVD-2026-0002");
    });

    it("blocks Forensic, Court, Admin, and Outsider from registering", async function () {
      const { registry, admin, forensic, court, outsider } = await deployFixture();
      for (const actor of [admin, forensic, court, outsider]) {
        await expect(
          registry
            .connect(actor)
            .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "x"),
        ).to.be.revertedWithCustomError(registry, "UnauthorizedRole");
      }
    });

    it("validates non-empty fields and rejects duplicate IDs", async function () {
      const { registry, police } = await deployFixture();

      await expect(
        registry
          .connect(police)
          .registerEvidence("", HASH_VALID, STORAGE_ID, META_URI, META_HASH, ""),
      ).to.be.revertedWithCustomError(registry, "EmptyField");

      await expect(
        registry
          .connect(police)
          .registerEvidence(EVIDENCE_ID, ethers.ZeroHash, STORAGE_ID, META_URI, META_HASH, ""),
      ).to.be.revertedWithCustomError(registry, "EmptyField");

      await expect(
        registry
          .connect(police)
          .registerEvidence(EVIDENCE_ID, HASH_VALID, "", META_URI, META_HASH, ""),
      ).to.be.revertedWithCustomError(registry, "EmptyField");

      await registry
        .connect(police)
        .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "first");

      await expect(
        registry
          .connect(police)
          .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "dup"),
      ).to.be.revertedWithCustomError(registry, "DuplicateEvidence");
    });
  });

  describe("Custody Transfers (request / accept / reject)", function () {
    it("transfers custody Police -> Forensic and handles rejection properly", async function () {
      const { registry, police, forensic, court, admin, outsider, police2 } = await deployFixture();
      await registry
        .connect(police)
        .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "init");

      // Non-custodian or unauthorized role cannot request transfer
      await expect(
        registry.connect(police2).requestTransfer(EVIDENCE_ID, forensic.address, "steal"),
      ).to.be.revertedWithCustomError(registry, "NotCurrentCustodian");

      await expect(
        registry.connect(court).requestTransfer(EVIDENCE_ID, forensic.address, "court"),
      ).to.be.revertedWithCustomError(registry, "UnauthorizedRole");

      await expect(
        registry.connect(admin).requestTransfer(EVIDENCE_ID, forensic.address, "admin"),
      ).to.be.revertedWithCustomError(registry, "UnauthorizedRole");

      // Invalid recipients (zero, self, admin, outsider)
      for (const bad of [ethers.ZeroAddress, police.address, admin.address, outsider.address]) {
        await expect(
          registry.connect(police).requestTransfer(EVIDENCE_ID, bad, "bad"),
        ).to.be.revertedWithCustomError(registry, "InvalidRecipient");
      }

      // Valid request to Forensic
      await expect(
        registry.connect(police).requestTransfer(EVIDENCE_ID, forensic.address, "To lab"),
      )
        .to.emit(registry, "TransferRequested")
        .withArgs(EVIDENCE_ID, EVIDENCE_ID, police.address, forensic.address, "To lab", anyValue);

      let ev = await registry.getEvidence(EVIDENCE_ID);
      expect(ev.status).to.equal(Status.InTransit);
      expect(ev.pendingCustodian).to.equal(forensic.address);

      // Cannot request another transfer while InTransit
      await expect(
        registry.connect(police).requestTransfer(EVIDENCE_ID, police2.address, "double"),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");

      // Wrong pending custodian cannot accept or reject
      await expect(
        registry.connect(police2).acceptTransfer(EVIDENCE_ID, "hijack"),
      ).to.be.revertedWithCustomError(registry, "NotPendingCustodian");
      await expect(
        registry.connect(police2).rejectTransfer(EVIDENCE_ID, "hijack"),
      ).to.be.revertedWithCustomError(registry, "NotPendingCustodian");

      // Forensic rejects once -> restores InCustody with police
      await expect(registry.connect(forensic).rejectTransfer(EVIDENCE_ID, "Seal broken"))
        .to.emit(registry, "TransferRejected")
        .withArgs(
          EVIDENCE_ID,
          EVIDENCE_ID,
          forensic.address,
          police.address,
          "Seal broken",
          anyValue,
        );

      ev = await registry.getEvidence(EVIDENCE_ID);
      expect(ev.status).to.equal(Status.InCustody);
      expect(ev.currentCustodian).to.equal(police.address);

      // Cannot accept/reject when not InTransit
      await expect(
        registry.connect(forensic).acceptTransfer(EVIDENCE_ID, "late"),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");
      await expect(
        registry.connect(forensic).rejectTransfer(EVIDENCE_ID, "late"),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");

      // Request again and accept
      await registry.connect(police).requestTransfer(EVIDENCE_ID, forensic.address, "Resend");
      await expect(registry.connect(forensic).acceptTransfer(EVIDENCE_ID, "Received"))
        .to.emit(registry, "TransferAccepted")
        .withArgs(EVIDENCE_ID, EVIDENCE_ID, police.address, forensic.address, "Received", anyValue);

      ev = await registry.getEvidence(EVIDENCE_ID);
      expect(ev.status).to.equal(Status.InCustody);
      expect(ev.currentCustodian).to.equal(forensic.address);
      expect(ev.pendingCustodian).to.equal(ethers.ZeroAddress);
    });

    it("blocks accept/reject from accounts without eligible role", async function () {
      const { registry, police, outsider } = await deployFixture();
      await registry
        .connect(police)
        .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "init");
      await expect(
        registry.connect(outsider).acceptTransfer(EVIDENCE_ID, "no"),
      ).to.be.revertedWithCustomError(registry, "UnauthorizedRole");
      await expect(
        registry.connect(outsider).rejectTransfer(EVIDENCE_ID, "no"),
      ).to.be.revertedWithCustomError(registry, "UnauthorizedRole");
    });
  });

  describe("Analysis, Verification, Presentation & Archival Lifecycle", function () {
    it("runs full happy path: Register -> Forensic -> Analysis -> Court Verify -> Present -> Archive", async function () {
      const { registry, admin, police, forensic, court } = await deployFixture();

      await registry
        .connect(police)
        .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "Collected");
      await registry.connect(police).requestTransfer(EVIDENCE_ID, forensic.address, "To lab");
      await registry.connect(forensic).acceptTransfer(EVIDENCE_ID, "Lab received");

      // Police cannot markUnderAnalysis
      await expect(registry.connect(police).markUnderAnalysis(EVIDENCE_ID, "nope")).to.be.reverted;

      // Start & complete analysis
      await expect(registry.connect(forensic).markUnderAnalysis(EVIDENCE_ID, "Extracting frames"))
        .to.emit(registry, "AnalysisStarted")
        .withArgs(EVIDENCE_ID, EVIDENCE_ID, forensic.address, "Extracting frames", anyValue);

      // Cannot verify or transfer while UnderAnalysis
      await expect(
        registry.connect(forensic).verifyHash(EVIDENCE_ID, HASH_VALID),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");
      await expect(
        registry.connect(forensic).requestTransfer(EVIDENCE_ID, court.address, "early"),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");

      await expect(registry.connect(forensic).completeAnalysis(EVIDENCE_ID, "Report uploaded"))
        .to.emit(registry, "AnalysisCompleted")
        .withArgs(EVIDENCE_ID, EVIDENCE_ID, forensic.address, "Report uploaded", anyValue);

      // Transfer to Court
      await registry.connect(forensic).requestTransfer(EVIDENCE_ID, court.address, "For trial");
      await registry.connect(court).acceptTransfer(EVIDENCE_ID, "Court clerk received");

      // Police/Admin cannot verifyHash
      await expect(
        registry.connect(police).verifyHash(EVIDENCE_ID, HASH_VALID),
      ).to.be.revertedWithCustomError(registry, "UnauthorizedRole");
      await expect(
        registry.connect(admin).verifyHash(EVIDENCE_ID, HASH_VALID),
      ).to.be.revertedWithCustomError(registry, "UnauthorizedRole");

      // Court verifies intact
      await expect(registry.connect(court).verifyHash(EVIDENCE_ID, HASH_VALID))
        .to.emit(registry, "EvidenceVerified")
        .withArgs(
          EVIDENCE_ID,
          EVIDENCE_ID,
          court.address,
          HASH_VALID,
          true,
          Status.Verified,
          anyValue,
        );

      // Re-verifying Verified keeps status Verified
      await registry.connect(forensic).verifyHash(EVIDENCE_ID, HASH_VALID);
      expect((await registry.getEvidence(EVIDENCE_ID)).status).to.equal(Status.Verified);

      // Non-court cannot markPresented; Admin cannot archive before Presented
      await expect(registry.connect(forensic).markPresented(EVIDENCE_ID, "no")).to.be.reverted;
      await expect(
        registry.connect(admin).archive(EVIDENCE_ID, "too early"),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");

      // Court marks Presented
      await expect(registry.connect(court).markPresented(EVIDENCE_ID, "Exhibit A"))
        .to.emit(registry, "EvidencePresented")
        .withArgs(EVIDENCE_ID, EVIDENCE_ID, court.address, "Exhibit A", anyValue);

      // Admin archives
      await expect(registry.connect(admin).archive(EVIDENCE_ID, "Case closed"))
        .to.emit(registry, "EvidenceArchived")
        .withArgs(EVIDENCE_ID, EVIDENCE_ID, admin.address, "Case closed", anyValue);

      const ev = await registry.getEvidence(EVIDENCE_ID);
      expect(ev.status).to.equal(Status.Archived);
      // Immutable fields unchanged
      expect(ev.sha256Hash).to.equal(HASH_VALID);
      expect(ev.storageId).to.equal(STORAGE_ID);

      // Terminal state blocks further verification or state changes
      await expect(
        registry.connect(court).verifyHash(EVIDENCE_ID, HASH_VALID),
      ).to.be.revertedWithCustomError(registry, "TerminalState");

      const history = await registry.getCustodyHistory(EVIDENCE_ID);
      expect(history.length).to.equal(11);
      expect(history[0].action).to.equal("COLLECTED_AND_REGISTERED");
      expect(history[10].action).to.equal("ARCHIVED");
    });

    it("marks Tampered (terminal) when candidateHash does not match", async function () {
      const { registry, police, forensic, court } = await deployFixture();
      await registry
        .connect(police)
        .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "init");

      await expect(
        registry.connect(forensic).verifyHash(EVIDENCE_ID, ethers.ZeroHash),
      ).to.be.revertedWithCustomError(registry, "EmptyField");

      await expect(registry.connect(forensic).verifyHash(EVIDENCE_ID, HASH_WRONG))
        .to.emit(registry, "EvidenceVerified")
        .withArgs(
          EVIDENCE_ID,
          EVIDENCE_ID,
          forensic.address,
          HASH_WRONG,
          false,
          Status.Tampered,
          anyValue,
        );

      expect((await registry.getEvidence(EVIDENCE_ID)).status).to.equal(Status.Tampered);

      // Terminal Tampered cannot be re-verified, transferred, or presented
      await expect(
        registry.connect(court).verifyHash(EVIDENCE_ID, HASH_VALID),
      ).to.be.revertedWithCustomError(registry, "TerminalState");
      await expect(
        registry.connect(police).requestTransfer(EVIDENCE_ID, forensic.address, "x"),
      ).to.be.revertedWithCustomError(registry, "TerminalState");
      await expect(
        registry.connect(court).markPresented(EVIDENCE_ID, "x"),
      ).to.be.revertedWithCustomError(registry, "TerminalState");
    });

    it("supports transferring a Verified item back into InCustody and rejecting a Verified transfer", async function () {
      const { registry, police, forensic, court } = await deployFixture();
      await registry
        .connect(police)
        .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "init");
      await registry.connect(forensic).verifyHash(EVIDENCE_ID, HASH_VALID);
      expect((await registry.getEvidence(EVIDENCE_ID)).status).to.equal(Status.Verified);

      // Transfer Verified item -> Reject restores Verified
      await registry.connect(police).requestTransfer(EVIDENCE_ID, court.address, "To court");
      await registry.connect(court).rejectTransfer(EVIDENCE_ID, "Wrong docket");
      expect((await registry.getEvidence(EVIDENCE_ID)).status).to.equal(Status.Verified);

      // Transfer Verified item -> Accept places in InCustody of Court
      await registry.connect(police).requestTransfer(EVIDENCE_ID, court.address, "Resubmit");
      await registry.connect(court).acceptTransfer(EVIDENCE_ID, "Accepted");
      expect((await registry.getEvidence(EVIDENCE_ID)).status).to.equal(Status.InCustody);
    });

    it("enforces custodian checks on markUnderAnalysis and completeAnalysis and status checks", async function () {
      const { registry, admin, police, forensic } = await deployFixture();
      await registry
        .connect(police)
        .registerEvidence(EVIDENCE_ID, HASH_VALID, STORAGE_ID, META_URI, META_HASH, "init");

      const forensic2 = (await ethers.getSigners())[7];
      await registry.connect(admin).grantRole(await registry.FORENSIC_ROLE(), forensic2.address);

      // Transfer to forensic
      await registry.connect(police).requestTransfer(EVIDENCE_ID, forensic.address, "To lab");
      await registry.connect(forensic).acceptTransfer(EVIDENCE_ID, "In lab");

      // Different forensic user cannot start analysis
      await expect(
        registry.connect(forensic2).markUnderAnalysis(EVIDENCE_ID, "other"),
      ).to.be.revertedWithCustomError(registry, "NotCurrentCustodian");

      // Cannot completeAnalysis before starting
      await expect(
        registry.connect(forensic).completeAnalysis(EVIDENCE_ID, "not started"),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");

      // Start analysis
      await registry.connect(forensic).markUnderAnalysis(EVIDENCE_ID, "start");

      // Cannot start again while UnderAnalysis
      await expect(
        registry.connect(forensic).markUnderAnalysis(EVIDENCE_ID, "twice"),
      ).to.be.revertedWithCustomError(registry, "InvalidStatusTransition");

      // Different forensic user cannot complete analysis
      await expect(
        registry.connect(forensic2).completeAnalysis(EVIDENCE_ID, "other"),
      ).to.be.revertedWithCustomError(registry, "NotCurrentCustodian");
    });

    it("reverts queries for nonexistent evidence ID", async function () {
      const { registry } = await deployFixture();
      await expect(registry.getEvidence("NONEXISTENT")).to.be.revertedWithCustomError(
        registry,
        "EvidenceNotFound",
      );
      await expect(registry.getCustodyHistory("NONEXISTENT")).to.be.revertedWithCustomError(
        registry,
        "EvidenceNotFound",
      );
    });
  });
});
