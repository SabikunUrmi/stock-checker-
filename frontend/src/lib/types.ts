export type Role = "owner" | "manager" | "staff";
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface User { id: string; email: string; full_name: string; is_active: boolean }
export interface Org {
  id: string; name: string; currency: string; country: string; timezone: string; role: Role; branch_ids: string[];
  expiry_warning_days: number; slow_moving_days: number; safety_stock_days: number; default_lead_time_days: number;
  restock_cover_days: number; restock_lookback_days: number;
}
export interface Branch { id: string; name: string; code: string | null; address: string | null; phone: string | null; is_active: boolean }
export interface Medicine {
  id: string; name: string; generic_name: string | null; brand: string | null; manufacturer: string | null; strength: string | null;
  dosage_form: string | null; category: string | null; barcode: string | null; unit: string; min_stock_threshold: number;
  description: string | null; is_active: boolean;
}
export interface Batch {
  id: string; branch_id: string; branch_name: string; medicine_id: string; medicine_name: string; supplier_id: string | null;
  batch_number: string; manufacturing_date: string | null; expiry_date: string; purchase_price: string; selling_price: string;
  initial_quantity: number; current_quantity: number; status: "ok" | "near_expiry" | "expired" | "depleted"; days_to_expiry: number; stock_value: string;
}
export interface Tx {
  id: string; branch_id: string; medicine_name: string | null; batch_number: string | null; type: string; quantity_delta: number;
  quantity_after: number; unit_cost: string | null; reason: string | null; occurred_at: string;
}
export interface StockLevel {
  branch_id: string; branch_name: string; medicine_id: string; medicine_name: string; min_stock_threshold: number;
  saleable_quantity: number; expired_quantity: number; saleable_value: string; expired_value: string; is_low: boolean;
}
export interface BranchValuation { branch_id: string; branch_name: string; saleable_cost_value: string; saleable_retail_value: string; expired_cost_value: string; saleable_units: number; expired_units: number }
export interface Valuation { currency: string; saleable_cost_value: string; saleable_retail_value: string; expired_cost_value: string; potential_gross_margin: string; method: string; branches: BranchValuation[] }
export interface ExpiryDashboard {
  currency: string; warning_days: number; expired_batches: number; expired_units: number; expired_cost_exposure: string;
  near_expiry_batches: number; near_expiry_units: number; near_expiry_cost_exposure: string; note: string;
  buckets: { key: string; label: string; batches: number; units: number; cost_exposure: string; retail_value: string }[];
}
export interface Supplier {
  id: string; name: string; contact_person: string | null; phone: string | null; email: string | null; address: string | null;
  payment_terms: string | null; lead_time_days: number; notes: string | null; is_active: boolean;
}
export interface POItem { id: string; medicine_id: string; medicine_name: string; ordered_quantity: number; received_quantity: number; unit_price: string; line_total: string }
export interface PO {
  id: string; po_number: string; status: "draft" | "submitted" | "partially_received" | "received" | "cancelled"; branch_id: string; branch_name: string;
  supplier_id: string; supplier_name: string; order_date: string; expected_date: string | null; notes: string | null;
  total_amount: string; paid_amount: string; outstanding_amount: string; payment_status: string; items: POItem[]; created_at: string;
}
export interface SaleItem { id: string; medicine_name: string; batch_number: string; expiry_date: string; quantity: number; returned_quantity: number; unit_price: string; line_discount: string; line_total: string }
export interface Sale {
  id: string; sale_number: string; status: string; branch_id: string; branch_name: string; payment_method: string; customer_name: string | null;
  subtotal: string; discount_amount: string; total_amount: string; refunded_amount: string; net_amount: string; sold_at: string; items: SaleItem[];
}
export interface DailySales { date: string; revenue: string; gross_profit: string; sales_count: number }
export interface MedicineSales { medicine_id: string; medicine_name: string; units_sold: number; revenue: string; cost_of_goods: string; gross_profit: string; margin_pct: string | null }
export interface Totals { revenue: string; cost_of_goods: string; gross_profit: string; margin_pct: string | null; units_sold: number; sales_count: number; average_sale_value: string | null }
export interface SalesPerformance { currency: string; period: { date_from: string; date_to: string }; totals: Totals; top_medicines: MedicineSales[]; daily: DailySales[]; note: string }
export interface Comparison {
  current: { period: { date_from: string; date_to: string }; totals: Totals }; previous_same_span: { period: { date_from: string; date_to: string }; totals: Totals };
  previous_full_month: { period: { date_from: string; date_to: string }; totals: Totals };
  change_vs_same_span: { revenue_change: string; revenue_change_pct: string | null; gross_profit_change: string; gross_profit_change_pct: string | null; units_change: number; sales_count_change: number };
  note: string;
}
export interface SlowItem { branch_id: string; branch_name: string; medicine_id: string; medicine_name: string; units_in_stock: number; tied_up_cost: string; last_sold_at: string | null; days_since_last_sale: number | null; days_in_stock: number }
export interface SlowReport { days: number; items: SlowItem[]; total_tied_up_cost: string; note: string }
export interface BranchPerf {
  branch_id: string; branch_name: string; revenue: string; gross_profit: string; margin_pct: string | null; sales_count: number; units_sold: number;
  inventory_cost_value: string; expired_cost_value: string; low_stock_count: number; stockout_risk_count: number; critical_count: number;
}
export interface BranchComparison { branches: BranchPerf[]; highest_stockout_risk_branch: string | null; note: string }
export interface Dashboard {
  currency: string; total_inventory_value: string; total_active_medicines: number; low_stock_products: number; near_expiry_batches: number;
  expired_inventory_value: string; todays_sales: string; todays_sales_count: number; pending_purchase_orders: number; pending_purchase_order_value: string;
  stockout_risks: number; sales_last_14_days: DailySales[]; top_medicines_30d: MedicineSales[];
}
export interface RestockItem {
  branch_id: string; branch_name: string; medicine_id: string; medicine_name: string; available_quantity: number; pending_po_quantity: number;
  min_stock_threshold: number; units_sold: number; observation_days: number; avg_daily_sales: string; days_of_stock_remaining: string | null;
  lead_time_days: number; lead_time_source: string; safety_stock: number; reorder_point: number; target_level: number; suggested_quantity: number;
  urgency: "critical" | "high" | "medium" | "none"; unit_cost: string | null; cost_source: string | null; estimated_cost: string | null;
  supplier_name: string | null; confidence: "low" | "ok"; calculation: string[];
}
export interface RestockReport { items: RestockItem[]; counts: Record<string, number>; total_estimated_cost: string; notes: string[]; lookback_days: number; cover_days: number; safety_days: number }
export interface Notification { id: string; branch_id: string | null; type: string; severity: "info" | "warning" | "critical"; title: string; message: string; is_read: boolean; created_at: string }
export interface Member { member_id: string; user_id: string; email: string; full_name: string; role: Role; is_active: boolean; branch_ids: string[] }
export interface ToolUse { name: string; arguments: Record<string, unknown>; result: Record<string, any>; is_error: boolean }
export interface Source { index: number; title: string; filename: string; page: number | null; excerpt: string; similarity: string }
export interface ChatMessage { id: string; role: "user" | "assistant" | "tool"; content: string | null; tool_calls: { name: string; arguments: unknown }[] | null; tool_name: string | null; tool_result: Record<string, any> | null; sources: Source[] | null; created_at: string }
export interface Conversation { id: string; title: string; updated_at: string }
export interface KDoc { id: string; title: string; filename: string; size_bytes: number; chunk_count: number; status: string; created_at: string }
export interface AuditLog { id: string; action: string; entity_type: string; entity_id: string | null; details: Record<string, unknown> | null; created_at: string }
