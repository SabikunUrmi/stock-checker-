import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// The app calls relative URLs (/api/v1/...). Node's fetch needs an absolute base: use the live backend.
const BASE = process.env.API_BASE ?? "http://localhost:8000";
const realFetch = globalThis.fetch;
globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) =>
  realFetch(typeof input === "string" && input.startsWith("/") ? BASE + input : input, init)) as typeof fetch;

class RO { observe() {} unobserve() {} disconnect() {} }
(globalThis as any).ResizeObserver = RO;
Element.prototype.scrollIntoView = () => {};

afterEach(() => { cleanup(); localStorage.clear(); });
