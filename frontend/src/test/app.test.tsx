import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";
import { api, login, PASSWORD, renderApp, seedOrg, uniqueEmail } from "./helpers";

let org: Awaited<ReturnType<typeof seedOrg>>;
beforeAll(async () => { org = await seedOrg(); });

async function signIn(email: string, password = PASSWORD) {
  const user = userEvent.setup();
  renderApp("/login");
  await user.type(await screen.findByLabelText(/email/i), email);
  await user.type(screen.getByLabelText(/password/i), password);
  await user.click(screen.getByRole("button", { name: /sign in/i }));
  return user;
}

describe("authentication and onboarding", () => {
  it("rejects a wrong password with a clear message and stays on the login page", async () => {
    await signIn(org.email, "wrong-password-1");
    expect(await screen.findByRole("alert")).toHaveTextContent(/incorrect email or password/i);
    expect(screen.getByRole("heading", { name: /welcome back/i })).toBeInTheDocument();
  });

  it("signs in and shows live dashboard figures", async () => {
    await signIn(org.email);
    expect(await screen.findByRole("heading", { name: /hello, olivia/i })).toBeInTheDocument();
    const card = (await screen.findByText("Active medicines")).closest("a")!;
    await waitFor(() => expect(within(card).getByText("2")).toBeInTheDocument());
    // inventory value at cost: 6*2 + 4*2 + 50*2 = 120
    const val = screen.getByText("Inventory value (at cost)").closest("a")!;
    await waitFor(() => expect(val).toHaveTextContent(/120/));
  });

  it("registers a new user and walks through organization setup to the dashboard", async () => {
    const user = userEvent.setup();
    renderApp("/register");
    await user.type(await screen.findByLabelText(/full name/i), "Nadia New");
    await user.type(screen.getByLabelText(/^email/i), uniqueEmail("new"));
    await user.type(screen.getByLabelText(/^password/i), PASSWORD);
    await user.type(screen.getByLabelText(/confirm password/i), PASSWORD);
    await user.click(screen.getByRole("button", { name: /create account/i }));
    expect(await screen.findByRole("heading", { name: /set up your pharmacy/i })).toBeInTheDocument();
    await user.type(screen.getByLabelText(/business \/ chain name/i), "Nadia Pharmacy");
    await user.type(screen.getByLabelText(/first branch name/i), "Gulshan");
    await user.click(screen.getByRole("button", { name: /create organization/i }));
    expect(await screen.findByRole("heading", { name: /hello, nadia/i })).toBeInTheDocument();
  });

  it("validates registration passwords before submitting", async () => {
    const user = userEvent.setup();
    renderApp("/register");
    await user.type(await screen.findByLabelText(/^password/i), "short");
    expect(await screen.findByText(/at least 10 characters/i, { selector: "p" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /create account/i })).toBeDisabled();
  });
});

describe("catalog, inventory and POS", () => {
  it("lists medicines, filters by search, and adds a new one", async () => {
    const user = await signIn(org.email);
    await user.click(await screen.findByRole("link", { name: /^medicines$/i }));
    expect(await screen.findByText("Napa 500")).toBeInTheDocument();
    expect(screen.getByText("Seclo 20")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/search medicines/i), "omepra");
    expect(await screen.findByText("Seclo 20")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Napa 500")).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: /add medicine/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/medicine name/i), "Alatrol 10");
    await user.click(within(dialog).getByRole("button", { name: /^save$/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await user.clear(screen.getByLabelText(/search medicines/i));
    await user.type(screen.getByLabelText(/search medicines/i), "alatrol");
    expect(await screen.findByText("Alatrol 10")).toBeInTheDocument();
  });

  it("shows batches with expiry status in Inventory", async () => {
    const user = await signIn(org.email);
    await user.click(await screen.findByRole("link", { name: /^inventory$/i }));
    expect(await screen.findByText(/batch N-SOON/i)).toBeInTheDocument();
    const row = screen.getByText(/batch N-SOON/i).closest("tr")!;
    expect(within(row).getByText(/near expiry/i)).toBeInTheDocument();
  });

  it("sells with FEFO batch selection, deducts stock and shows a receipt", async () => {
    const user = await signIn(org.email);
    await user.click(await screen.findByRole("link", { name: /sales \/ pos/i }));
    await waitFor(() => expect(screen.getAllByRole("option", { name: "Main Branch" }).length).toBeGreaterThanOrEqual(2)); // top bar + POS selects, loaded asynchronously
    await user.selectOptions(await screen.findByLabelText(/^branch\b/i, { selector: "select" }), org.b1.id);
    await user.click(screen.getByPlaceholderText(/search medicine/i));
    await user.type(screen.getByPlaceholderText(/search medicine/i), "napa");
    await user.click(await screen.findByRole("button", { name: /napa 500/i }));
    const line = (await screen.findByText(/Napa 500 · 500 mg/)).closest("li")!;
    await user.click(within(line).getByRole("button", { name: /increase/i }));
    await user.click(within(line).getByRole("button", { name: /increase/i }));
    await user.click(within(line).getByRole("button", { name: /increase/i }));
    // 4 units: the near-expiry batch (4 @ 2.50) must be drawn first
    expect(await within(line).findByText(/4 from batch N-SOON/i)).toBeInTheDocument();
    await user.click(within(line).getByRole("button", { name: /increase/i }));
    expect(await within(line).findByText(/4 from batch N-SOON.*\+ 1 from batch N-LATE/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /complete sale/i }));
    const receipt = await screen.findByRole("dialog");
    expect(within(receipt).getByText(/sale completed/i)).toBeInTheDocument();
    expect(receipt).toHaveTextContent(/13\.00/); // 4 x 2.50 + 1 x 3.00
    const batches = await api.call("GET", "/inventory/batches?in_stock_only=true", undefined, org.token);
    // the earliest-expiry batch was drained first and is now depleted (so absent from the in-stock list)
    expect(Object.fromEntries(batches.items.map((b: any) => [b.batch_number, b.current_quantity]))).toEqual({ "N-LATE": 5, "S-1": 50 });
  });

  it("blocks completing a sale that exceeds saleable stock", async () => {
    const user = await signIn(org.email);
    await user.click(await screen.findByRole("link", { name: /sales \/ pos/i }));
    await waitFor(() => expect(screen.getAllByRole("option", { name: "Main Branch" }).length).toBeGreaterThanOrEqual(2)); // top bar + POS selects, loaded asynchronously
    await user.selectOptions(await screen.findByLabelText(/^branch\b/i, { selector: "select" }), org.b1.id);
    await user.click(screen.getByPlaceholderText(/search medicine/i));
    await user.type(screen.getByPlaceholderText(/search medicine/i), "seclo");
    await user.click(await screen.findByRole("button", { name: /seclo 20/i }));
    const line = (await screen.findByText(/Seclo 20 · 20 mg/)).closest("li")!;
    const qty = within(line).getByLabelText("Quantity");
    await user.clear(qty);
    await user.type(qty, "500");
    expect(await within(line).findByText(/only 50 in stock/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /complete sale/i })).toBeDisabled();
  });
});

describe("roles and the assistant", () => {
  it("hides owner-only navigation and manager actions from staff, and redirects direct visits", async () => {
    const user = await signIn(org.staffEmail);
    expect(await screen.findByRole("heading", { name: /hello, sam/i })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: /main/i });
    expect(within(nav).getByRole("link", { name: /sales \/ pos/i })).toBeInTheDocument();
    for (const hidden of [/users & roles/i, /settings/i, /purchase orders/i, /suppliers/i, /analytics/i, /branches/i]) expect(within(nav).queryByRole("link", { name: hidden })).not.toBeInTheDocument();
    await user.click(within(nav).getByRole("link", { name: /^medicines$/i }));
    await screen.findByText("Napa 500");
    expect(screen.queryByRole("button", { name: /add medicine/i })).not.toBeInTheDocument();
  });

  it("redirects staff away from an owner-only URL", async () => {
    localStorage.setItem("pharmastock.token", await login(org.staffEmail));
    renderApp("/users");
    expect(await screen.findByRole("heading", { name: /hello, sam/i })).toBeInTheDocument();
  });

  it("owner can see users & roles with the audit log", async () => {
    localStorage.setItem("pharmastock.token", await login(org.email));
    renderApp("/users");
    expect(await screen.findByText("Sam Staff")).toBeInTheDocument();
    expect(await screen.findByText("member.create")).toBeInTheDocument();
  });

  it("assistant offers example questions and surfaces a clear error when the AI service is not configured", async () => {
    localStorage.setItem("pharmastock.token", await login(org.email));
    const user = userEvent.setup();
    renderApp("/assistant");
    expect(await screen.findByText(/ask about your pharmacy/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /which medicines are running low/i }));
    expect(await screen.findByText(/which medicines are running low\?/i, { selector: "div" })).toBeInTheDocument();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/GEMINI_API_KEY|not configured/i);
    expect(within(alert).getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("expiry page reports near-expiry exposure from real batches", async () => {
    const fresh = await seedOrg(); // its own organization: earlier tests consumed the shared org's near-expiry batch
    localStorage.setItem("pharmastock.token", await login(fresh.email));
    renderApp("/expiry");
    expect(await screen.findByRole("heading", { name: /expiry management/i })).toBeInTheDocument();
    expect(await screen.findByText(/batch N-SOON/i)).toBeInTheDocument();
    const card = screen.getByText("Near-expiry batches").closest("div")!.parentElement!;
    expect(card).toHaveTextContent("1"); // one near-expiry batch
    expect(card).toHaveTextContent("4 units within 90 days");
    // cost exposure of that batch: 4 units x 2.00
    expect(screen.getByText("Near-expiry exposure (cost)").closest("div")!.parentElement!).toHaveTextContent(/8\.00/);
  });
});
