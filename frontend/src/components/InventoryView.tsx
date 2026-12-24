import { useEffect, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Boxes,
  CheckCircle2,
  Edit3,
  FileCheck2,
  Plus,
  PlusCircle,
  Tag,
  Truck,
} from 'lucide-react';
import {
  api,
  type InventoryProduct,
  type ProductCategory,
  type SupplierOffer,
  type SupplierSummary,
} from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import { ModalShell } from './ModalShell';
import { MotionButton } from './MotionButton';
import { StatusBadge } from './StatusBadge';

interface InventoryViewProps {
  token: string;
  businessId: string;
  currencyCode: string;
  purchasingBudget: string | null;
  defaultLocationId: string | null;
  products: InventoryProduct[];
  categories: ProductCategory[];
  suppliers: SupplierSummary[];
  onRefresh: () => Promise<void>;
  onOpenApprovals: () => void;
  onToast: (kind: 'success' | 'error', text: string) => void;
}

type ModalMode = 'product' | 'editProduct' | 'supplier' | 'offer' | null;

export function InventoryView({
  token,
  businessId,
  currencyCode,
  purchasingBudget,
  defaultLocationId,
  products,
  categories,
  suppliers,
  onRefresh,
  onOpenApprovals,
  onToast,
}: InventoryViewProps) {
  const [selectedProductId, setSelectedProductId] = useState<string | null>(
    products[0]?.product_id ?? null,
  );
  const selectedProduct =
    products.find((p) => p.product_id === selectedProductId) ?? products[0] ?? null;

  const [offers, setOffers] = useState<SupplierOffer[]>([]);
  const [loadingOffers, setLoadingOffers] = useState(false);
  const [creatingPoSupplierId, setCreatingPoSupplierId] = useState<string | null>(null);
  const [justSavedOfferProdId, setJustSavedOfferProdId] = useState<string | null>(null);
  const [quickPoResult, setQuickPoResult] = useState<{
    productId: string;
    poNumber: string;
    totalAmount: string;
    currencyCode: string;
  } | null>(null);

  const [movementType, setMovementType] = useState('STOCK_RECEIVED');
  const [qtyChange, setQtyChange] = useState('');
  const [notes, setNotes] = useState('');
  const [submittingMove, setSubmittingMove] = useState(false);

  const [modal, setModal] = useState<ModalMode>(null);
  const [savingModal, setSavingModal] = useState(false);

  // Add / Edit Product state
  const [sku, setSku] = useState('');
  const [prodName, setProdName] = useState('');
  const [catId, setCatId] = useState('');
  const [creatingNewCat, setCreatingNewCat] = useState(false);
  const [newCatName, setNewCatName] = useState('');
  const [unitCost, setUnitCost] = useState('');
  const [sellingPrice, setSellingPrice] = useState('');
  const [reorderPt, setReorderPt] = useState('');
  const [targetQty, setTargetQty] = useState('');
  const [initialStock, setInitialStock] = useState('');

  // Add Supplier state
  const [supName, setSupName] = useState('');
  const [supEmail, setSupEmail] = useState('');
  const [supPhone, setSupPhone] = useState('');

  // Add Supplier Offer state
  const [offerSupId, setOfferSupId] = useState(suppliers[0]?.id ?? '');
  const [offerProdId, setOfferProdId] = useState(products[0]?.product_id ?? '');
  const [offerPrice, setOfferPrice] = useState('');
  const [offerMoq, setOfferMoq] = useState('');
  const [offerPack, setOfferPack] = useState('');
  const [offerLead, setOfferLead] = useState('');
  const [offerStatus, setOfferStatus] = useState('AVAILABLE');

  const activeProdId = selectedProduct?.product_id ?? null;
  const activeDesiredQty = selectedProduct
    ? String(
        Math.max(
          1,
          Number(selectedProduct.target_stock_quantity) -
            Number(selectedProduct.available_quantity),
        ),
      )
    : '1';

  useEffect(() => {
    if (!activeProdId) return;
    let cancelled = false;
    api
      .compareSuppliers(token, businessId, activeProdId, activeDesiredQty)
      .then((data) => {
        if (!cancelled) {
          setOffers(data);
          setLoadingOffers(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadingOffers(false);
          onToast('error', err instanceof Error ? err.message : 'Failed to load suppliers');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeDesiredQty, activeProdId, businessId, onToast, suppliers.length, token]);

  const refreshSelectedOffers = (prodId: string, desired: string) => {
    setLoadingOffers(true);
    void api
      .compareSuppliers(token, businessId, prodId, desired)
      .then((data) => setOffers(data))
      .catch((err) =>
        onToast('error', err instanceof Error ? err.message : 'Failed to load suppliers'),
      )
      .finally(() => setLoadingOffers(false));
  };

  const handleInspectProduct = async (prod: InventoryProduct) => {
    setSelectedProductId(prod.product_id);
    setQuickPoResult(null);
    triggerHaptic('light');
  };

  const handleQuickDraftPo = async (offer: SupplierOffer) => {
    if (!selectedProduct) return;
    setCreatingPoSupplierId(offer.supplier_id);
    triggerHaptic('medium');
    try {
      const res = await api.quickDraftPo(
        token,
        businessId,
        selectedProduct.product_id,
        offer.supplier_id,
      );
      setQuickPoResult({
        productId: selectedProduct.product_id,
        poNumber: res.purchase_order.po_number,
        totalAmount: res.purchase_order.total_amount,
        currencyCode: res.purchase_order.currency_code,
      });
      setJustSavedOfferProdId(null);
      triggerHaptic('success');
      onToast('success', res.message);
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Could not create Draft PO');
    } finally {
      setCreatingPoSupplierId(null);
    }
  };

  const handleMovement = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedProduct || !defaultLocationId) return;
    setSubmittingMove(true);
    triggerHaptic('medium');
    try {
      await api.recordStockMovement(token, businessId, {
        product_id: selectedProduct.product_id,
        location_id: defaultLocationId,
        movement_type: movementType,
        quantity_change: qtyChange,
        notes: notes || undefined,
      });
      triggerHaptic('success');
      onToast(
        'success',
        `Recorded ${movementType} for ${selectedProduct.name} (${selectedProduct.sku})`,
      );
      setQtyChange('');
      setNotes('');
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Movement failed');
    } finally {
      setSubmittingMove(false);
    }
  };

  const resolveSelectedCategoryId = async (): Promise<string | null> => {
    if (creatingNewCat || categories.length === 0) {
      const trimmed = newCatName.trim();
      if (!trimmed) return null;
      const existing = categories.find(
        (c) => c.name.toLowerCase() === trimmed.toLowerCase(),
      );
      if (existing) return existing.id;
      const created = await api.createCategory(token, businessId, { name: trimmed });
      return created.id;
    }
    return catId || null;
  };

  const handleSaveModal = async (e: FormEvent) => {
    e.preventDefault();
    setSavingModal(true);
    triggerHaptic('medium');
    try {
      if (modal === 'product') {
        const resolvedCatId = await resolveSelectedCategoryId();
        await api.createProduct(token, businessId, {
          sku,
          name: prodName,
          category_id: resolvedCatId,
          unit_cost: unitCost || undefined,
          selling_price: sellingPrice || undefined,
          reorder_point: reorderPt || '0',
          target_stock_quantity: targetQty || reorderPt || '0',
          initial_stock: initialStock || '0',
        });
        onToast('success', `Created product ${prodName} (${sku})`);
      } else if (modal === 'editProduct' && selectedProduct) {
        const resolvedCatId = await resolveSelectedCategoryId();
        await api.updateProduct(token, businessId, selectedProduct.product_id, {
          name: prodName,
          category_id: resolvedCatId,
          unit_cost: unitCost || undefined,
          selling_price: sellingPrice || undefined,
          reorder_point: reorderPt,
          target_stock_quantity: targetQty,
        });
        onToast('success', `Updated ${prodName} (${selectedProduct.sku})`);
      } else if (modal === 'supplier') {
        await api.createSupplier(token, businessId, {
          name: supName,
          email: supEmail || undefined,
          phone: supPhone || undefined,
        });
        onToast('success', `Added supplier ${supName}`);
      } else if (modal === 'offer') {
        const targetProductId = offerProdId || products[0]?.product_id || '';
        await api.upsertSupplierOffer(token, businessId, {
          supplier_id: offerSupId || suppliers[0]?.id,
          product_id: targetProductId,
          unit_price: offerPrice,
          minimum_order_quantity: offerMoq || '1',
          pack_size: offerPack || '1',
          lead_time_days: Number(offerLead || 3),
          availability_status: offerStatus,
        });
        setSelectedProductId(targetProductId);
        setJustSavedOfferProdId(targetProductId);
        setQuickPoResult(null);
        onToast('success', 'Saved supplier offer');
        await onRefresh();
        const refreshedProd =
          products.find((p) => p.product_id === targetProductId) ?? selectedProduct;
        const desired = refreshedProd
          ? String(
              Math.max(
                1,
                Number(refreshedProd.target_stock_quantity) -
                  Number(refreshedProd.available_quantity),
              ),
            )
          : '1';
        refreshSelectedOffers(targetProductId, desired);
        triggerHaptic('success');
        setModal(null);
        return;
      }
      triggerHaptic('success');
      setModal(null);
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Save failed');
    } finally {
      setSavingModal(false);
    }
  };

  const openAddProduct = () => {
    triggerHaptic('light');
    setSku('');
    setProdName('');
    setCatId('');
    setNewCatName('');
    setCreatingNewCat(categories.length === 0);
    setUnitCost('');
    setSellingPrice('');
    setReorderPt('');
    setTargetQty('');
    setInitialStock('');
    setModal('product');
  };

  const openEditProduct = () => {
    if (!selectedProduct) return;
    const matchedCat = categories.find(
      (c) => c.name === selectedProduct.category_name,
    );
    setProdName(selectedProduct.name);
    setCatId(matchedCat?.id ?? '');
    setNewCatName('');
    setCreatingNewCat(categories.length === 0);
    setUnitCost(selectedProduct.unit_cost ?? '');
    setSellingPrice(selectedProduct.selling_price ?? '');
    setReorderPt(selectedProduct.reorder_point);
    setTargetQty(selectedProduct.target_stock_quantity);
    setModal('editProduct');
  };

  const activeLabel = selectedProduct
    ? `${selectedProduct.name} (${selectedProduct.sku})`
    : '';
  const needsRestock = Boolean(
    selectedProduct &&
      (selectedProduct.is_out_of_stock ||
        selectedProduct.is_low_stock ||
        selectedProduct.demand_risk !== 'HEALTHY'),
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs text-neutral-400">
          30-day sales velocity & supplier lead-time risk calculated automatically from stock movements.
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <MotionButton
            type="button"
            variant="primary"
            size="xs"
            icon={<Plus className="size-3.5" />}
            onClick={openAddProduct}
          >
            Add Product
          </MotionButton>
          <MotionButton
            type="button"
            variant="secondary"
            size="xs"
            icon={<Truck className="size-3.5 text-[#4ade80]" />}
            onClick={() => {
              triggerHaptic('light');
              setSupName('');
              setSupEmail('');
              setSupPhone('');
              setModal('supplier');
            }}
          >
            Add Supplier
          </MotionButton>
          <MotionButton
            type="button"
            variant="secondary"
            size="xs"
            icon={<Tag className="size-3.5 text-[#facc15]" />}
            onClick={() => {
              triggerHaptic('light');
              setOfferSupId(suppliers[0]?.id ?? '');
              setOfferProdId(selectedProduct?.product_id ?? products[0]?.product_id ?? '');
              setOfferPrice('');
              setOfferMoq('');
              setOfferPack('');
              setOfferLead('');
              setModal('offer');
            }}
          >
            Add Supplier Offer
          </MotionButton>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="amicro-card rounded-3xl p-6 xl:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <Boxes className="size-5 text-[#4ade80]" />
              <h2 className="text-lg font-semibold tracking-[-0.015em] text-white">
                Inventory & Demand Positions ({products.length})
              </h2>
            </div>
            {selectedProduct && (
              <MotionButton
                type="button"
                variant="ghost"
                size="xs"
                icon={<Edit3 className="size-3" />}
                onClick={openEditProduct}
              >
                Edit {activeLabel}
              </MotionButton>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-separate [border-spacing:0_6px] text-left text-sm">
              <thead>
                <tr className="text-xs uppercase tracking-wider text-neutral-500">
                  <th className="border-b border-white/[0.08] py-2.5 pl-4 pr-3">Product</th>
                  <th className="border-b border-white/[0.08] px-2 py-2.5 text-right">Available</th>
                  <th className="border-b border-white/[0.08] px-2 py-2.5 text-right">Reorder Pt</th>
                  <th className="border-b border-white/[0.08] px-2 py-2.5 text-right">Sales/Day</th>
                  <th className="border-b border-white/[0.08] px-2 py-2.5 text-right">Days Left</th>
                  <th className="border-b border-white/[0.08] py-2.5 pl-2 pr-4 text-right">Risk</th>
                </tr>
              </thead>
              <tbody>
                {products.map((prod) => {
                  const isSelected = selectedProduct?.product_id === prod.product_id;
                  const cellSurface = isSelected
                    ? 'bg-[#4ade80]/[0.07] border-[#4ade80]/30'
                    : 'bg-[#0d0d0d]/50 border-white/[0.04] group-hover:bg-white/[0.04] group-hover:border-white/[0.10]';
                  return (
                    <tr
                      key={prod.product_id}
                      onClick={() => handleInspectProduct(prod)}
                      className="group cursor-pointer"
                    >
                      <td
                        className={`rounded-l-2xl border-y border-l py-3 pl-4 pr-3 transition-colors duration-150 ${cellSurface}`}
                      >
                        <div className="flex items-center gap-2">
                          <span
                            className={`size-1.5 shrink-0 rounded-full transition-colors duration-150 ${
                              isSelected
                                ? 'bg-[#4ade80] shadow-[0_0_8px_rgba(74,222,128,0.8)]'
                                : 'bg-transparent group-hover:bg-white/25'
                            }`}
                          />
                          <div className="min-w-0">
                            <div className="font-medium text-white">{prod.name}</div>
                            <div className="text-xs text-neutral-500">
                              <span className="font-mono">{prod.sku}</span>
                              {prod.category_name ? ` · ${prod.category_name}` : ''}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td
                        className={`border-y px-2 py-3 text-right font-mono font-semibold text-white transition-colors duration-150 ${cellSurface}`}
                      >
                        {Number(prod.available_quantity)}
                      </td>
                      <td
                        className={`border-y px-2 py-3 text-right font-mono text-neutral-400 transition-colors duration-150 ${cellSurface}`}
                      >
                        {Number(prod.reorder_point)}
                      </td>
                      <td
                        className={`border-y px-2 py-3 text-right font-mono text-neutral-300 transition-colors duration-150 ${cellSurface}`}
                      >
                        {Number(prod.avg_daily_sales) > 0
                          ? Number(prod.avg_daily_sales).toFixed(1)
                          : '—'}
                      </td>
                      <td
                        className={`border-y px-2 py-3 text-right font-mono text-neutral-300 transition-colors duration-150 ${cellSurface}`}
                      >
                        {prod.days_of_stock_left !== null
                          ? `${Number(prod.days_of_stock_left).toFixed(1)}d`
                          : '—'}
                      </td>
                      <td
                        className={`rounded-r-2xl border-y border-r py-3 pl-2 pr-4 text-right transition-colors duration-150 ${cellSurface}`}
                      >
                        <StatusBadge status={prod.demand_risk} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="space-y-6">
          <div className="amicro-card rounded-3xl p-5">
            <h3 className="mb-3 flex items-center gap-2 text-base font-semibold text-white">
              <Truck className="size-4 shrink-0 text-[#4ade80]" />
              <span className="truncate">
                Supplier Offers {activeLabel ? `· ${activeLabel}` : ''}
              </span>
            </h3>

            {!selectedProduct ? (
              <p className="text-xs text-neutral-400">Select a product row to inspect offers.</p>
            ) : loadingOffers ? (
              <p className="text-xs text-neutral-400">Loading supplier terms...</p>
            ) : offers.length === 0 ? (
              <div className="amicro-stage rounded-2xl p-3 text-xs text-amber-300">
                No active eligible supplier offer for {activeLabel}.
              </div>
            ) : (
              <div className="space-y-2.5">
                {selectedProduct &&
                  quickPoResult?.productId === selectedProduct.product_id && (
                    <div className="rounded-2xl border border-[#4ade80]/35 bg-[#4ade80]/10 p-3 text-xs">
                      <div className="flex items-center gap-1.5 font-semibold text-[#4ade80]">
                        <CheckCircle2 className="size-3.5 shrink-0" />
                        <span>
                          {quickPoResult.poNumber} queued for approval (
                          {Number(quickPoResult.totalAmount).toLocaleString()}{' '}
                          {quickPoResult.currencyCode})
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          triggerHaptic('light');
                          onOpenApprovals();
                        }}
                        className="mt-2 inline-flex cursor-pointer items-center gap-1 text-xs font-semibold text-white underline-offset-2 hover:text-[#4ade80] hover:underline"
                      >
                        <span>Review in Approvals & POs</span>
                        <ArrowRight className="size-3" />
                      </button>
                    </div>
                  )}

                {selectedProduct && needsRestock && (
                  <div className="rounded-2xl border border-[#facc15]/30 bg-[#facc15]/10 p-3 text-xs text-[#fef08a]">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-[#facc15]" />
                      <div>
                        <div className="font-semibold">
                          {justSavedOfferProdId === selectedProduct.product_id
                            ? 'Offer saved for at-risk stock'
                            : 'Restock recommended'}
                        </div>
                        <p className="mt-0.5 text-[11px] text-[#fef08a]/85">
                          {selectedProduct.name} is{' '}
                          {selectedProduct.demand_risk.replace(/_/g, ' ').toLowerCase()}.{' '}
                          {purchasingBudget !== null
                            ? `Using your ${currencyCode} ${Number(purchasingBudget).toLocaleString()} saved purchasing budget.`
                            : 'Click Generate Draft PO below to order at target stock / MOQ.'}
                        </p>
                      </div>
                    </div>
                  </div>
                )}

                {offers.map((offer) => {
                  const minTotalWithTax =
                    Number(offer.minimum_order_quantity) * Number(offer.unit_price) * 1.05;
                  const budgetTooLow =
                    purchasingBudget !== null && Number(purchasingBudget) < minTotalWithTax;

                  return (
                    <div
                      key={offer.supplier_product_id}
                      className="amicro-stage rounded-2xl p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-white">{offer.supplier_name}</span>
                        <StatusBadge status={offer.availability_status} />
                      </div>
                      <div className="mt-1.5 grid grid-cols-2 gap-1 text-neutral-400">
                        <span>
                          Price:{' '}
                          <strong className="text-[#4ade80]">
                            {Number(offer.unit_price).toFixed(2)} {currencyCode}
                          </strong>
                        </span>
                        <span>Lead time: {offer.lead_time_days}d</span>
                        <span>MOQ: {Number(offer.minimum_order_quantity)}</span>
                        <span>Pack: {Number(offer.pack_size)}</span>
                      </div>

                      {needsRestock && (
                        <div className="mt-2.5 border-t border-white/[0.06] pt-2.5">
                          {budgetTooLow ? (
                            <p className="text-[11px] text-amber-300">
                              Saved budget ({currencyCode}{' '}
                              {Number(purchasingBudget).toLocaleString()}) is below MOQ minimum (~
                              {currencyCode} {Math.ceil(minTotalWithTax).toLocaleString()} incl.
                              tax).
                            </p>
                          ) : (
                            <MotionButton
                              type="button"
                              variant="primary"
                              size="xs"
                              status={
                                creatingPoSupplierId === offer.supplier_id ? 'loading' : 'idle'
                              }
                              icon={<FileCheck2 className="size-3.5" />}
                              onClick={() => void handleQuickDraftPo(offer)}
                              className="w-full rounded-xl"
                            >
                              {creatingPoSupplierId === offer.supplier_id
                                ? 'Generating Draft PO...'
                                : 'Generate Draft PO'}
                            </MotionButton>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {selectedProduct && defaultLocationId && (
            <div className="amicro-card rounded-3xl p-5">
              <h3 className="mb-3 flex items-center gap-2 text-base font-semibold text-white">
                <PlusCircle className="size-4 shrink-0 text-[#facc15]" />
                <span className="truncate">Record Stock Movement · {selectedProduct.name}</span>
              </h3>
              <form onSubmit={handleMovement} className="space-y-3 text-xs">
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Movement Type
                  </label>
                  <select
                    value={movementType}
                    onChange={(e) => setMovementType(e.target.value)}
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  >
                    <option value="STOCK_RECEIVED">Stock Received (+ add units)</option>
                    <option value="STOCK_SOLD">Stock Sold (- subtract units)</option>
                    <option value="STOCK_RESERVED">Reserve Stock (+ lock for order)</option>
                    <option value="STOCK_RELEASED">Release Reservation (+ unlock)</option>
                    <option value="STOCK_ADJUSTMENT">Manual Adjustment (+/-)</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Quantity Change (use negative for sold, e.g. -5)
                  </label>
                  <input
                    type="number"
                    step="0.001"
                    required
                    value={qtyChange}
                    onChange={(e) => setQtyChange(e.target.value)}
                    placeholder="e.g. 10 or -5"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Reason / Reference Note (Optional)
                  </label>
                  <input
                    type="text"
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="e.g. Restock delivery #104 or Retail sale"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>

                <MotionButton
                  type="submit"
                  variant="secondary"
                  status={submittingMove ? 'loading' : 'idle'}
                  className="w-full rounded-xl"
                >
                  {submittingMove ? 'Saving...' : `Apply to ${activeLabel}`}
                </MotionButton>
              </form>
            </div>
          )}
        </div>
      </div>

      <div className="amicro-card rounded-3xl p-6">
        <h3 className="mb-3 text-base font-semibold text-white">
          Supplier Directory ({suppliers.length})
        </h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {suppliers.map((sup) => (
            <div key={sup.id} className="amicro-stage rounded-2xl p-4 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-white">{sup.name}</span>
                <StatusBadge status={sup.is_active ? 'AVAILABLE' : 'REJECTED'} />
              </div>
              <div className="mt-2 space-y-1 text-neutral-400">
                <div>Offers: {sup.offered_products_count} SKU(s)</div>
                <div>
                  Fastest lead:{' '}
                  {sup.min_lead_time_days !== null ? `${sup.min_lead_time_days} days` : '—'}
                </div>
                {sup.email && <div className="truncate text-neutral-500">{sup.email}</div>}
              </div>
            </div>
          ))}
        </div>
      </div>

      <ModalShell
        open={modal !== null}
        onClose={() => setModal(null)}
        title={
          modal === 'product'
            ? 'Add New Product'
            : modal === 'editProduct'
              ? `Edit ${activeLabel}`
              : modal === 'supplier'
                ? 'Add Supplier'
                : 'Add / Update Supplier Offer'
        }
      >
        <form onSubmit={handleSaveModal} className="space-y-3 text-xs">
          {(modal === 'product' || modal === 'editProduct') && (
            <>
              {modal === 'product' && (
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Item Code (SKU)
                  </label>
                  <input
                    type="text"
                    required
                    value={sku}
                    onChange={(e) => setSku(e.target.value)}
                    placeholder="e.g. GS-HUB-01"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Product Name
                </label>
                <input
                  type="text"
                  required
                  value={prodName}
                  onChange={(e) => setProdName(e.target.value)}
                  placeholder="e.g. USB-C 7-in-1 Hub"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                />
              </div>

              <div>
                <div className="mb-1 flex items-center justify-between gap-2">
                  <label className="block text-[11px] uppercase tracking-wider text-neutral-400">
                    Category (Optional)
                  </label>
                  {categories.length > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        setCreatingNewCat((v) => !v);
                        setNewCatName('');
                      }}
                      className="cursor-pointer text-[11px] font-medium text-[#4ade80] hover:underline"
                    >
                      {creatingNewCat ? 'Choose existing' : '+ New category'}
                    </button>
                  )}
                </div>

                {creatingNewCat || categories.length === 0 ? (
                  <input
                    type="text"
                    value={newCatName}
                    onChange={(e) => setNewCatName(e.target.value)}
                    placeholder="Type new category (e.g. Monitors, Cables)"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                ) : (
                  <select
                    value={catId}
                    onChange={(e) => setCatId(e.target.value)}
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  >
                    <option value="">No category</option>
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Unit Cost ({currencyCode})
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={unitCost}
                    onChange={(e) => setUnitCost(e.target.value)}
                    placeholder="e.g. 10.00"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Selling Price ({currencyCode})
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={sellingPrice}
                    onChange={(e) => setSellingPrice(e.target.value)}
                    placeholder="e.g. 25.00"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Reorder Alert Threshold
                  </label>
                  <input
                    type="number"
                    min="0"
                    required
                    value={reorderPt}
                    onChange={(e) => setReorderPt(e.target.value)}
                    placeholder="e.g. 20 units"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Target Stock Level
                  </label>
                  <input
                    type="number"
                    min="0"
                    required
                    value={targetQty}
                    onChange={(e) => setTargetQty(e.target.value)}
                    placeholder="e.g. 100 units"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              </div>

              {modal === 'product' && (
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Initial Opening Stock (Units on Hand Now)
                  </label>
                  <input
                    type="number"
                    step="0.001"
                    min="0"
                    value={initialStock}
                    onChange={(e) => setInitialStock(e.target.value)}
                    placeholder="e.g. 0 (or current warehouse count)"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              )}
            </>
          )}

          {modal === 'supplier' && (
            <>
              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Supplier Company Name
                </label>
                <input
                  type="text"
                  required
                  value={supName}
                  onChange={(e) => setSupName(e.target.value)}
                  placeholder="e.g. Emirates Express Tech Supply"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Contact Email (Optional)
                </label>
                <input
                  type="email"
                  value={supEmail}
                  onChange={(e) => setSupEmail(e.target.value)}
                  placeholder="orders@supplier.com"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Phone Number (Optional)
                </label>
                <input
                  type="text"
                  value={supPhone}
                  onChange={(e) => setSupPhone(e.target.value)}
                  placeholder="+971-4-555-0199"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                />
              </div>
            </>
          )}

          {modal === 'offer' && (
            <>
              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Supplier
                </label>
                <select
                  value={offerSupId}
                  onChange={(e) => setOfferSupId(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                >
                  {suppliers.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Product
                </label>
                <select
                  value={offerProdId}
                  onChange={(e) => setOfferProdId(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                >
                  {products.map((p) => (
                    <option key={p.product_id} value={p.product_id}>
                      {p.name} ({p.sku})
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Supplier Unit Price ({currencyCode})
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    required
                    value={offerPrice}
                    onChange={(e) => setOfferPrice(e.target.value)}
                    placeholder="e.g. 12.00"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Delivery Lead Time (Days)
                  </label>
                  <input
                    type="number"
                    min="0"
                    required
                    value={offerLead}
                    onChange={(e) => setOfferLead(e.target.value)}
                    placeholder="e.g. 3"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Minimum Order Qty (MOQ)
                  </label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={offerMoq}
                    onChange={(e) => setOfferMoq(e.target.value)}
                    placeholder="e.g. 10"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Pack / Box Size Multiple
                  </label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={offerPack}
                    onChange={(e) => setOfferPack(e.target.value)}
                    placeholder="e.g. 5"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Availability Status
                </label>
                <select
                  value={offerStatus}
                  onChange={(e) => setOfferStatus(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                >
                  <option value="AVAILABLE">AVAILABLE (Ready to order)</option>
                  <option value="LIMITED">LIMITED (Low supplier stock)</option>
                  <option value="UNAVAILABLE">UNAVAILABLE (Temporarily out)</option>
                </select>
              </div>
            </>
          )}

          <MotionButton
            type="submit"
            variant="primary"
            status={savingModal ? 'loading' : 'idle'}
            className="w-full rounded-xl"
          >
            {savingModal ? 'Saving...' : 'Save Changes'}
          </MotionButton>
        </form>
      </ModalShell>
    </div>
  );
}
