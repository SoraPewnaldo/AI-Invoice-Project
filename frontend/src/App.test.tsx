import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const mockFetch = vi.fn();

describe("App Dashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("fetch", mockFetch);

    mockFetch.mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "ok",
              app_name: "AI Invoice Intelligence Agent",
              version: "1.0.0",
              database_dialect: "sqlite",
              active_llm_provider: "mock",
              configured_llm_mode: "auto",
              chroma_collections: { purchase_orders: 5, vendor_policies: 4, processed_invoices: 0 },
              purchase_order_count: 5,
              invoice_count: 0,
            }),
            { status: 200 }
          )
        );
      }
      if (url.endsWith("/samples")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                filename: "INV-2026-1001_matched.pdf",
                label: "INV-2026-1001 — Clean PO Match",
                scenario: "Matches PO-2026-001",
                expected_outcome: "Matched",
              },
            ]),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
    });
  });

  it("renders dashboard header, health badges, and sample invoice scenario", async () => {
    render(<App />);

    expect(screen.getByText("AI Invoice Intelligence Agent")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("LLM: mock")).toBeInTheDocument();
    });
    expect(screen.getByText("INV-2026-1001 — Clean PO Match")).toBeInTheDocument();
  });
});
