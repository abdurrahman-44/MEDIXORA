import {
  Activity,
  BarChart3,
  Boxes,
  Building2,
  ClipboardCheck,
  Factory,
  FileText,
  FlaskConical,
  Landmark,
  Pill,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Truck,
  Users,
  Warehouse,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  id: string;
  label: string;
  path: string;
  icon: LucideIcon;
  phase: number;
  description: string;
}

export interface NavSection {
  title: string;
  items: NavItem[];
}

export const NAVIGATION_SECTIONS: NavSection[] = [
  {
    title: "Executive & Platform",
    items: [
      {
        id: "overview",
        label: "System Overview",
        path: "/",
        icon: Activity,
        phase: 1,
        description: "Live API health, database connectivity, and modular ERP foundation.",
      },
      {
        id: "enterprise",
        label: "Enterprise Admin",
        path: "/enterprise",
        icon: Building2,
        phase: 2,
        description: "Companies, branches, warehouses, users, RBAC roles, and system settings.",
      },
    ],
  },
  {
    title: "Production & Quality",
    items: [
      {
        id: "manufacturing",
        label: "Manufacturing",
        path: "/manufacturing",
        icon: Factory,
        phase: 5,
        description: "Formulations, Bill of Materials, production orders, and batch creation.",
      },
      {
        id: "quality",
        label: "Quality (QA / QC)",
        path: "/quality",
        icon: FlaskConical,
        phase: 6,
        description: "Inspections, lab tests, batch release approvals, quarantine, CAPA, and recalls.",
      },
      {
        id: "products",
        label: "Medicine Catalog",
        path: "/products",
        icon: Pill,
        phase: 3,
        description: "Medicines, categories, SKUs, barcodes, UoM, and storage requirements.",
      },
    ],
  },
  {
    title: "Supply Chain & Logistics",
    items: [
      {
        id: "suppliers",
        label: "Suppliers & GMP",
        path: "/suppliers",
        icon: ClipboardCheck,
        phase: 3,
        description: "Supplier registration, compliance verification, GMP certificates, and status controls.",
      },
      {
        id: "procurement",
        label: "Procurement Orders",
        path: "/procurement",
        icon: ClipboardCheck,
        phase: 4,
        description: "Purchase requisitions, PO approvals, goods receiving notes, and supplier invoices.",
      },
      {
        id: "inventory",
        label: "Inventory & Batches",
        path: "/inventory",
        icon: Boxes,
        phase: 4,
        description: "Batch-level stock ledger, FEFO allocation, reservations, and expiry tracking.",
      },
      {
        id: "warehouses",
        label: "Warehouses",
        path: "/warehouses",
        icon: Warehouse,
        phase: 7,
        description: "Multi-warehouse storage locations, stock transfers, and reconciliations.",
      },
      {
        id: "distribution",
        label: "Distribution & Logistics",
        path: "/distribution",
        icon: Truck,
        phase: 7,
        description: "Branch replenishment, shipments, tracking, proof of delivery, and returns.",
      },
    ],
  },
  {
    title: "Pharmacy & Clinical Retail",
    items: [
      {
        id: "pos",
        label: "Pharmacy & POS",
        path: "/pos",
        icon: ShoppingCart,
        phase: 8,
        description: "Branch operations, barcode POS, FEFO checkout, invoices, and cashier shifts.",
      },
      {
        id: "prescriptions",
        label: "Prescriptions",
        path: "/prescriptions",
        icon: FileText,
        phase: 8,
        description: "Prescription intake, document uploads, pharmacist review, and dispensing logs.",
      },
    ],
  },
  {
    title: "Corporate & Intelligence",
    items: [
      {
        id: "finance",
        label: "Finance & Accounting",
        path: "/finance",
        icon: Landmark,
        phase: 9,
        description: "Chart of accounts, double-entry general ledger, AP/AR, budgets, and P&L.",
      },
      {
        id: "hr",
        label: "Human Resources",
        path: "/hr",
        icon: Users,
        phase: 9,
        description: "Employees, departments, shifts, attendance, leave, and payroll.",
      },
      {
        id: "ai",
        label: "AI Intelligence",
        path: "/ai",
        icon: Sparkles,
        phase: 10,
        description: "Advisory demand forecasting, expiry risk, stockout alerts, and anomaly detection.",
      },
      {
        id: "reports",
        label: "Reports & Audit",
        path: "/reports",
        icon: BarChart3,
        phase: 11,
        description: "Notifications, PDF/Excel exports, executive analytics, and immutable audit logs.",
      },
      {
        id: "compliance",
        label: "Security & Audit",
        path: "/audit",
        icon: ShieldCheck,
        phase: 11,
        description: "Immutable activity trail and regulatory compliance traceability.",
      },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAVIGATION_SECTIONS.flatMap((s) => s.items);
