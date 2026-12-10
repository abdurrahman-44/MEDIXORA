# MEDIXORA — UML Workflow & Sequence Diagrams

## Workflow A: Pharmaceutical Manufacturing & Quality Release Gate

```mermaid
sequenceDiagram
    actor MfgMgr as Manufacturing Manager
    participant MfgAPI as Manufacturing Service
    participant Inv as Inventory Ledger (FEFO)
    actor QA as QA Release Officer
    participant QAAPI as Quality Service

    MfgMgr->>MfgAPI: Create Production Order (Formulation + BOM)
    MfgMgr->>MfgAPI: Reserve Raw Materials
    MfgAPI->>Inv: SELECT FOR UPDATE + FEFO Reserve (WH-RAW)
    MfgMgr->>MfgAPI: Start Production
    MfgAPI->>Inv: Consume Reservations (PRODUCTION_ISSUE)
    MfgMgr->>MfgAPI: Complete Production Order
    MfgAPI->>Inv: Register Batch (PENDING_QC) + Post to QUARANTINE
    Note over Inv: Batch is NOT saleable automatically!
    QA->>QAAPI: Record Inspection + Lab Test Results
    QA->>QAAPI: Approve Release (quality:batch:release)
    QAAPI->>Inv: Atomic QC_RELEASE (QUARANTINE -> ON_HAND)
```

## Workflow D: Pharmacy POS Checkout & Pharmacist Prescription Control

```mermaid
sequenceDiagram
    actor Pharm as Licensed Pharmacist
    participant RxAPI as Prescription Service
    participant PosAPI as POS Service
    participant Inv as Inventory Ledger (FEFO)

    Pharm->>RxAPI: Register Prescription & Approve Review
    Pharm->>PosAPI: Checkout Cart (branch_id, prescription_id, items)
    PosAPI->>RxAPI: Verify Prescription APPROVED & Qty Limit
    PosAPI->>Inv: Lock & Allocate RELEASED, Non-Expired Batches (FEFO)
    PosAPI->>Inv: Post POS_SALE Ledger Deduction
    PosAPI-->>Pharm: Invoice + Payment + Dispensing Traceability Record
```

## Workflow E: Enterprise Product Recall & Immediate Blocking

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: QA Initiates Recall (Batch -> RECALLED, ALL Stock -> RECALLED Bucket)
    ACTIVE --> RECONCILED: Returns & Affected Locations Reconciled
    RECONCILED --> CLOSED: Authorized QA Closure
    CLOSED --> [*]
```
