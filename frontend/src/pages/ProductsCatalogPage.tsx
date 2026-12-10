import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Barcode, Package, Plus, Search, Snowflake, Tags } from "lucide-react";

import { ErrorState, LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useAuth } from "@/context/AuthContext";
import { productsApi } from "@/lib/api";

type CatalogTab = "catalog" | "categories";

export function ProductsCatalogPage() {
  const [tab, setTab] = useState<CatalogTab>("catalog");
  const [search, setSearch] = useState("");
  const [productType, setProductType] = useState("");
  const [barcodeInput, setBarcodeInput] = useState("");
  const [barcodeResult, setBarcodeResult] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);

  const [formState, setFormState] = useState({
    category_id: "",
    base_uom_id: "",
    product_type: "FINISHED_MEDICINE",
    product_code: "",
    sku: "",
    barcode: "",
    generic_name: "",
    brand_name: "",
    strength_label: "",
    storage_condition: "AMBIENT_15_25C",
    requires_prescription: false,
    reorder_level: 100,
    standard_cost: 1.0,
    unit_sell_price: 2.5,
  });

  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const categoriesQuery = useQuery({
    queryKey: ["products", "categories"],
    queryFn: productsApi.listCategories,
  });

  const uomsQuery = useQuery({
    queryKey: ["products", "uoms"],
    queryFn: productsApi.listUoms,
  });

  const productsQuery = useQuery({
    queryKey: ["products", "list", productType, search],
    queryFn: () =>
      productsApi.listProducts({ page: 1, pageSize: 30, productType, search }),
  });

  const createProductMutation = useMutation({
    mutationFn: productsApi.createProduct,
    onSuccess: () => {
      setShowCreateForm(false);
      setFormState((prev) => ({
        ...prev,
        product_code: "",
        sku: "",
        barcode: "",
        generic_name: "",
        brand_name: "",
        strength_label: "",
      }));
      void queryClient.invalidateQueries({ queryKey: ["products", "list"] });
    },
  });

  const handleBarcodeLookup = async () => {
    if (!barcodeInput.trim()) return;
    setBarcodeResult(null);
    try {
      const match = await productsApi.lookupBarcode(barcodeInput.trim());
      setBarcodeResult(
        `Matched ${match.product.brand_name} (${match.product.sku}) via ${match.matched_on} · 1 ${match.unit_uom_code} = ${match.conversion_factor} ${match.product.base_uom_code}`
      );
    } catch (err) {
      setBarcodeResult(err instanceof Error ? err.message : "Barcode not found.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            Medicine &amp; Material Product Catalog
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Master registry of finished medicines, APIs, raw materials, packaging, barcodes, and storage specs.
          </p>
        </div>
        {hasPermission("products:catalog:write") && (
          <Button size="sm" onClick={() => setShowCreateForm((v) => !v)}>
            <Plus className="h-4 w-4" />
            {showCreateForm ? "Close Form" : "Register Product"}
          </Button>
        )}
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-slate-800 pb-3">
        <button
          type="button"
          onClick={() => setTab("catalog")}
          className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium ${
            tab === "catalog"
              ? "bg-teal-500/15 text-teal-200 ring-1 ring-teal-500/40"
              : "text-slate-400 hover:bg-slate-800/60"
          }`}
        >
          <Package className="h-3.5 w-3.5" />
          Product Master ({productsQuery.data?.meta.total_items ?? "—"})
        </button>
        <button
          type="button"
          onClick={() => setTab("categories")}
          className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium ${
            tab === "categories"
              ? "bg-teal-500/15 text-teal-200 ring-1 ring-teal-500/40"
              : "text-slate-400 hover:bg-slate-800/60"
          }`}
        >
          <Tags className="h-3.5 w-3.5" />
          Categories &amp; Units of Measure
        </button>
      </div>

      {/* Create Product Drawer */}
      {showCreateForm && (
        <Card>
          <CardHeader>
            <CardTitle>Register New Product</CardTitle>
            <CardDescription>
              Stores factual specifications and storage controls (no autonomous clinical advice).
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-4"
              onSubmit={(e) => {
                e.preventDefault();
                createProductMutation.mutate({
                  ...formState,
                  barcode: formState.barcode.trim() || null,
                });
              }}
            >
              <input
                placeholder="Product Code (e.g. MED-010)"
                value={formState.product_code}
                onChange={(e) => setFormState({ ...formState, product_code: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
                required
              />
              <input
                placeholder="SKU (e.g. MX-MED-010)"
                value={formState.sku}
                onChange={(e) => setFormState({ ...formState, sku: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
                required
              />
              <input
                placeholder="Barcode (Optional)"
                value={formState.barcode}
                onChange={(e) => setFormState({ ...formState, barcode: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              />
              <select
                value={formState.product_type}
                onChange={(e) => setFormState({ ...formState, product_type: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              >
                <option value="FINISHED_MEDICINE">FINISHED_MEDICINE</option>
                <option value="RAW_MATERIAL">RAW_MATERIAL</option>
                <option value="PACKAGING_MATERIAL">PACKAGING_MATERIAL</option>
              </select>

              <input
                placeholder="Generic Name"
                value={formState.generic_name}
                onChange={(e) => setFormState({ ...formState, generic_name: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs sm:col-span-2"
                required
              />
              <input
                placeholder="Brand Name"
                value={formState.brand_name}
                onChange={(e) => setFormState({ ...formState, brand_name: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs sm:col-span-2"
                required
              />

              <select
                value={formState.category_id}
                onChange={(e) => setFormState({ ...formState, category_id: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
                required
              >
                <option value="">Select Category...</option>
                {(categoriesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </select>

              <select
                value={formState.base_uom_id}
                onChange={(e) => setFormState({ ...formState, base_uom_id: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
                required
              >
                <option value="">Select Base UoM...</option>
                {(uomsQuery.data ?? []).map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.code} — {u.name}
                  </option>
                ))}
              </select>

              <select
                value={formState.storage_condition}
                onChange={(e) => setFormState({ ...formState, storage_condition: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              >
                <option value="AMBIENT_15_25C">AMBIENT (15°C–25°C)</option>
                <option value="COLD_CHAIN_2_8C">COLD CHAIN (2°C–8°C)</option>
                <option value="CONTROLLED_DRY">CONTROLLED DRY</option>
                <option value="LIGHT_PROTECTED">LIGHT PROTECTED</option>
              </select>

              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={formState.requires_prescription}
                  onChange={(e) =>
                    setFormState({ ...formState, requires_prescription: e.target.checked })
                  }
                />
                Prescription Required (Rx)
              </label>

              <div className="sm:col-span-4 flex items-center justify-between pt-2">
                {createProductMutation.isError ? (
                  <span className="text-xs text-rose-300">
                    {(createProductMutation.error as Error).message}
                  </span>
                ) : (
                  <span />
                )}
                <Button type="submit" size="sm" disabled={createProductMutation.isPending}>
                  {createProductMutation.isPending ? "Saving..." : "Save Product"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {tab === "catalog" && (
        <div className="space-y-4">
          {/* Filter + Barcode Scanner Bar */}
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search SKU, generic, brand, barcode..."
                  className="w-full rounded-lg border border-slate-700 bg-navy-900 py-2 pl-8 pr-3 text-xs text-slate-100"
                />
              </div>
              <select
                value={productType}
                onChange={(e) => setProductType(e.target.value)}
                className="rounded-lg border border-slate-700 bg-navy-900 px-3 py-2 text-xs text-slate-100"
              >
                <option value="">All Types</option>
                <option value="FINISHED_MEDICINE">Finished Medicines</option>
                <option value="RAW_MATERIAL">Raw Materials</option>
                <option value="PACKAGING_MATERIAL">Packaging</option>
              </select>
            </div>

            <div className="flex gap-2">
              <div className="relative flex-1">
                <Barcode className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-teal-400" />
                <input
                  value={barcodeInput}
                  onChange={(e) => setBarcodeInput(e.target.value)}
                  placeholder="Scan or enter barcode to test lookup..."
                  className="w-full rounded-lg border border-slate-700 bg-navy-900 py-2 pl-8 pr-3 font-mono text-xs text-slate-100"
                />
              </div>
              <Button variant="secondary" size="sm" onClick={() => void handleBarcodeLookup()}>
                Lookup
              </Button>
            </div>
          </div>

          {barcodeResult && (
            <div className="rounded-lg border border-teal-500/30 bg-teal-500/10 px-4 py-2 text-xs text-teal-200">
              {barcodeResult}
            </div>
          )}

          {productsQuery.isLoading ? (
            <LoadingState label="Loading pharmaceutical product catalog..." />
          ) : productsQuery.isError ? (
            <ErrorState
              message={(productsQuery.error as Error).message}
              onRetry={() => void productsQuery.refetch()}
            />
          ) : (
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-3">SKU / Barcode</th>
                        <th className="px-4 py-3">Brand &amp; Generic</th>
                        <th className="px-4 py-3">Type / Category</th>
                        <th className="px-4 py-3">Storage &amp; Control</th>
                        <th className="px-4 py-3">UoM / Price</th>
                        <th className="px-4 py-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {(productsQuery.data?.items ?? []).map((p) => (
                        <tr key={p.id} className="hover:bg-slate-800/30">
                          <td className="px-4 py-3">
                            <div className="font-mono text-cyan-300">{p.sku}</div>
                            <div className="font-mono text-[11px] text-slate-500">
                              {p.barcode || "No barcode"}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <div className="font-medium text-slate-100">
                              {p.brand_name}{" "}
                              {p.strength_label && (
                                <span className="font-mono text-slate-400">
                                  ({p.strength_label})
                                </span>
                              )}
                            </div>
                            <div className="text-slate-400">{p.generic_name}</div>
                          </td>
                          <td className="px-4 py-3">
                            <Badge variant="neutral">{p.product_type}</Badge>
                            <div className="mt-1 text-[11px] text-slate-400">{p.category_name}</div>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {p.storage_condition === "COLD_CHAIN_2_8C" && (
                                <Badge variant="accent">
                                  <Snowflake className="h-3 w-3" />
                                  2°C–8°C
                                </Badge>
                              )}
                              {p.requires_prescription && <Badge variant="warning">Rx</Badge>}
                              {p.is_controlled_substance && (
                                <Badge variant="danger">Controlled</Badge>
                              )}
                              {!p.requires_prescription &&
                                p.storage_condition !== "COLD_CHAIN_2_8C" && (
                                  <span className="text-[11px] text-slate-400">
                                    {p.storage_condition}
                                  </span>
                                )}
                            </div>
                          </td>
                          <td className="px-4 py-3 font-mono text-slate-200">
                            <div>Base: {p.base_uom_code}</div>
                            <div className="text-[11px] text-slate-400">
                              Cost ${p.standard_cost} · Sell ${p.unit_sell_price}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <Badge variant={p.status === "ACTIVE" ? "success" : "warning"}>
                              {p.status}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {tab === "categories" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Product Categories</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {(categoriesQuery.data ?? []).map((cat) => (
                <div
                  key={cat.id}
                  className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-100">{cat.name}</span>
                    <span className="font-mono text-cyan-300">{cat.code}</span>
                  </div>
                  {cat.description && (
                    <p className="mt-1 text-slate-400">{cat.description}</p>
                  )}
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Units of Measure (UoM)</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-2">
              {(uomsQuery.data ?? []).map((u) => (
                <div
                  key={u.id}
                  className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold text-cyan-300">{u.code}</span>
                    <Badge variant="neutral">{u.uom_type}</Badge>
                  </div>
                  <p className="mt-1 text-slate-300">{u.name}</p>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
