import { useState, type FormEvent } from 'react';
import { Boxes, PlusCircle, Truck } from 'lucide-react';
import { motion } from 'motion/react';
import { api, type InventoryProduct, type SupplierOffer, type SupplierSummary } from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import { StatusBadge } from './StatusBadge';

interface InventoryViewProps {
  token: string;
  businessId: string;
  currencyCode: string;
  defaultLocationId: string | null;
  products: InventoryProduct[];
  suppliers: SupplierSummary[];
  onRefresh: () => Promise<void>;
  onToast: (kind: 'success' | 'error', text: string) => void;
}

export function InventoryView({
  token,
  businessId,
  currencyCode,
  defaultLocationId,
  products,
  suppliers,
  onRefresh,
  onToast,
}: InventoryViewProps) {
  const [selectedProduct, setSelectedProduct] = useState<InventoryProduct | null>(
    products[0] ?? null,
  );
  const [offers, setOffers] = useState<SupplierOffer[]>([]);
  const [loadingOffers, setLoadingOffers] = useState(false);

  const [movementType, setMovementType] = useState('STOCK_RECEIVED');
  const [qtyChange, setQtyChange] = useState('10');
  const [notes, setNotes] = useState('');
  const [submittingMove, setSubmittingMove] = useState(false);

  const handleInspectProduct = async (prod: InventoryProduct) => {
    setSelectedProduct(prod);
    triggerHaptic('light');
    setLoadingOffers(true);
    try {
      const desired = Math.max(
        1,
        Number(prod.target_stock_quantity) - Number(prod.available_quantity),
      );
      const data = await api.compareSuppliers(
        token,
        businessId,
        prod.product_id,
        String(desired),
      );
      setOffers(data);
    } catch (err) {
      onToast('error', err instanceof Error ? err.message : 'Failed to load suppliers');
    } finally {
      setLoadingOffers(false);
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
      onToast('success', `Recorded ${movementType} for ${selectedProduct.sku}`);
      setNotes('');
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Movement failed');
    } finally {
      setSubmittingMove(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="amicro-card rounded-3xl p-6 xl:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Boxes className="size-5 text-[#4ade80]" />
              <h2 className="text-lg font-semibold tracking-[-0.015em] text-white">
                Inventory Positions
              </h2>
            </div>
            <span className="text-xs text-neutral-400">
              Click any SKU to compare suppliers & adjust stock
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-white/[0.08] text-xs uppercase tracking-wider text-neutral-500">
                  <th className="py-2.5 pr-3">Product</th>
                  <th className="px-3 py-2.5 text-right">On Hand</th>
                  <th className="px-3 py-2.5 text-right">Reserved</th>
                  <th className="px-3 py-2.5 text-right">Available</th>
                  <th className="px-3 py-2.5 text-right">Reorder Pt</th>
                  <th className="py-2.5 pl-3 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {products.map((prod) => {
                  const isSelected = selectedProduct?.product_id === prod.product_id;
                  const status = prod.is_out_of_stock
                    ? 'OUT_OF_STOCK'
                    : prod.is_low_stock
                      ? 'LOW_STOCK'
                      : 'HEALTHY';
                  return (
                    <tr
                      key={prod.product_id}
                      onClick={() => handleInspectProduct(prod)}
                      className={`cursor-pointer transition-colors duration-150 ${
                        isSelected ? 'bg-white/[0.07]' : 'hover:bg-white/[0.04]'
                      }`}
                    >
                      <td className="py-3 pr-3">
                        <div className="font-medium text-white">{prod.name}</div>
                        <div className="text-xs text-neutral-500">
                          <span className="font-mono">{prod.sku}</span>
                          {prod.category_name ? ` · ${prod.category_name}` : ''}
                        </div>
                      </td>
                      <td className="px-3 py-3 text-right font-mono text-neutral-300">
                        {Number(prod.on_hand_quantity)}
                      </td>
                      <td className="px-3 py-3 text-right font-mono text-neutral-400">
                        {Number(prod.reserved_quantity)}
                      </td>
                      <td className="px-3 py-3 text-right font-mono font-semibold text-white">
                        {Number(prod.available_quantity)}
                      </td>
                      <td className="px-3 py-3 text-right font-mono text-neutral-400">
                        {Number(prod.reorder_point)}
                      </td>
                      <td className="py-3 pl-3 text-right">
                        <StatusBadge status={status} />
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
              <Truck className="size-4 text-[#4ade80]" />
              <span>
                Supplier Offers {selectedProduct ? `· ${selectedProduct.sku}` : ''}
              </span>
            </h3>

            {!selectedProduct ? (
              <p className="text-xs text-neutral-400">Select a product row to inspect offers.</p>
            ) : loadingOffers ? (
              <p className="text-xs text-neutral-400">Loading supplier terms...</p>
            ) : offers.length === 0 ? (
              <div className="amicro-stage rounded-2xl p-3 text-xs text-amber-300">
                No active eligible supplier offer for {selectedProduct.name}.
              </div>
            ) : (
              <div className="space-y-2.5">
                {offers.map((offer) => (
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
                        Price: <strong className="text-[#4ade80]">{Number(offer.unit_price).toFixed(2)} {currencyCode}</strong>
                      </span>
                      <span>Lead time: {offer.lead_time_days}d</span>
                      <span>MOQ: {Number(offer.minimum_order_quantity)}</span>
                      <span>Pack: {Number(offer.pack_size)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {selectedProduct && defaultLocationId && (
            <div className="amicro-card rounded-3xl p-5">
              <h3 className="mb-3 flex items-center gap-2 text-base font-semibold text-white">
                <PlusCircle className="size-4 text-[#facc15]" />
                <span>Record Stock Movement</span>
              </h3>
              <form onSubmit={handleMovement} className="space-y-3 text-xs">
                <select
                  value={movementType}
                  onChange={(e) => setMovementType(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                >
                  <option value="STOCK_RECEIVED">STOCK_RECEIVED (+)</option>
                  <option value="STOCK_SOLD">STOCK_SOLD (-)</option>
                  <option value="STOCK_RESERVED">STOCK_RESERVED (+)</option>
                  <option value="STOCK_RELEASED">STOCK_RELEASED (+)</option>
                  <option value="STOCK_ADJUSTMENT">STOCK_ADJUSTMENT (+/-)</option>
                </select>
                <input
                  type="number"
                  step="0.001"
                  required
                  value={qtyChange}
                  onChange={(e) => setQtyChange(e.target.value)}
                  placeholder="Quantity delta (negative for sold)"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                />
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Reason / reference note"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                />
                <motion.button
                  whileTap={{ scale: 0.97 }}
                  type="submit"
                  disabled={submittingMove}
                  className="w-full cursor-pointer rounded-xl bg-white/[0.1] py-2 font-semibold text-white transition-colors duration-150 hover:bg-white/[0.16] disabled:opacity-60"
                >
                  {submittingMove ? 'Saving...' : `Apply to ${selectedProduct.sku}`}
                </motion.button>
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
    </div>
  );
}
