# MEDIXORA — Complete Entity-Relationship Diagram (PostgreSQL)

```mermaid
erDiagram
    companies ||--o{ branches : operates
    companies ||--o{ warehouses : owns
    companies ||--o{ departments : defines
    companies ||--o{ employees : employs
    companies ||--o{ users : authenticates
    companies ||--o{ roles : configures
    roles }o--o{ permissions : grants
    users }o--o{ roles : assigned_with_scope

    companies ||--o{ product_categories : classifies
    companies ||--o{ units_of_measure : standardizes
    product_categories ||--o{ products : groups
    products ||--o{ product_units : converts

    companies ||--o{ suppliers : contracts
    suppliers ||--o{ supplier_verifications : audited_by
    suppliers ||--o{ purchase_orders : fulfills
    purchase_orders ||--|{ purchase_order_items : contains
    purchase_orders ||--o{ goods_receipts : receives
    goods_receipts ||--|{ goods_receipt_items : registers

    products ||--o{ batches : tracks
    batches ||--o{ inventory_balances : stocked_at
    batches ||--o{ stock_transactions : immutable_ledger
    inventory_balances ||--o{ stock_reservations : reserves

    products ||--o{ formulations : specifies
    formulations ||--|{ bill_of_materials : requires
    formulations ||--o{ production_orders : schedules
    production_orders ||--o{ production_batches : produces
    production_batches ||--|| batches : creates_pending_qc

    batches ||--o{ quality_inspections : inspected_by
    quality_inspections ||--|{ quality_test_results : measures
    quality_inspections ||--o{ quality_approvals : decides_release
    products ||--o{ product_recalls : recalls
    product_recalls ||--|{ recall_batch_items : blocks_lots

    warehouses ||--o{ warehouse_transfers : transfers
    warehouses ||--o{ distribution_orders : dispatches
    distribution_orders ||--o{ shipments : ships
    shipments ||--o| deliveries : proves_pod

    branches ||--o{ prescriptions : reviews
    branches ||--o{ sales : sells
    sales ||--|{ sale_items : allocates_fefo
    sales ||--|{ payments : settles
    prescriptions ||--o{ dispensing_records : traces

    companies ||--o{ chart_of_accounts : maintains
    journal_entries ||--|{ journal_entry_lines : balances_double_entry
    chart_of_accounts ||--o{ journal_entry_lines : posts
    companies ||--o{ model_versions : versions_ai
    model_versions ||--o{ ai_predictions : generates
    ai_predictions ||--|{ ai_prediction_inputs : explains
```
