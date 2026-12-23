import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type * as ApiModule from "../lib/api";
import { api, ApiError } from "../lib/api";
import type { Me } from "../lib/types";
import { pending, renderWithProviders, TEST_SESSION } from "../test/utils";
import { AssistantRoute } from "./AssistantRoute";

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof ApiModule>("../lib/api");
  const { mockedApi } = await import("../test/utils");
  return { ...actual, api: mockedApi(actual.api) };
});

const me = vi.mocked(api.me);

const ME: Me = {
  id: TEST_SESSION.userId,
  created_at: "2026-11-23T10:00:00Z",
  rating_count: 12,
  ratings_needed: 0,
  has_taste_profile: true,
  taste_updated_at: null,
  data_notice_required: false,
  data_notice_accepted_at: null,
};

function at(route: string) {
  return renderWithProviders(
    <Routes>
      <Route index element={<p>home</p>} />
      <Route
        path="assistant"
        element={
          <AssistantRoute>
            <p>assistant screen</p>
          </AssistantRoute>
        }
      />
    </Routes>,
    { route, path: "/*" },
  );
}

beforeEach(() => {
  me.mockReset();
});

// TZ 1.38: with ASSISTANT_ENABLED=false the web has no /assistant route (the API also refuses).
describe("AssistantRoute", () => {
  it("shows the assistant while the server offers it", async () => {
    me.mockResolvedValue({ ...ME, assistant_enabled: true });
    at("/assistant");
    expect(await screen.findByText("assistant screen")).toBeInTheDocument();
  });

  it.each([
    ["off", { ...ME, assistant_enabled: false }],
    ["missing", ME],
  ])("sends a visit to /assistant home while the flag is %s", async (_, body) => {
    me.mockResolvedValue(body);
    at("/assistant");
    expect(await screen.findByText("home")).toBeInTheDocument();
    expect(screen.queryByText("assistant screen")).toBeNull();
  });

  it("goes home when /me fails", async () => {
    me.mockRejectedValue(new ApiError(0, "offline"));
    at("/assistant");
    expect(await screen.findByText("home")).toBeInTheDocument();
  });

  it("shows nothing while /me is loading, so the screen never flashes", () => {
    me.mockReturnValue(pending());
    at("/assistant");
    expect(screen.queryByText("assistant screen")).toBeNull();
    expect(screen.queryByText("home")).toBeNull();
  });
});
