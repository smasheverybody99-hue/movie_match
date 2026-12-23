import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useSearchParams } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type * as ApiModule from "../lib/api";
import { api, ApiError } from "../lib/api";
import type { Me } from "../lib/types";
import { pending, renderWithProviders, TEST_SESSION } from "../test/utils";
import { AppShell } from "./Layout";

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof ApiModule>("../lib/api");
  const { mockedApi } = await import("../test/utils");
  return { ...actual, api: mockedApi(actual.api) };
});

const me = vi.mocked(api.me);

function meWith(assistant_enabled: boolean | undefined): Me {
  return {
    id: TEST_SESSION.userId,
    created_at: "2026-11-23T10:00:00Z",
    rating_count: 12,
    ratings_needed: 0,
    has_taste_profile: true,
    taste_updated_at: null,
    data_notice_required: false,
    data_notice_accepted_at: null,
    ...(assistant_enabled === undefined ? {} : { assistant_enabled }),
  };
}

function sectionNames(): (string | null)[] {
  const [sidebar] = screen.getAllByRole("navigation", { name: "Main sections" });
  return within(sidebar as HTMLElement)
    .getAllByRole("link")
    .map((a) => a.textContent);
}

beforeEach(() => {
  me.mockReset();
  me.mockResolvedValue(meWith(true));
});

function SearchProbe() {
  const [params] = useSearchParams();
  return <p data-testid="q">{params.get("q")}</p>;
}

function shellAt(route: string) {
  return renderWithProviders(
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<p>home</p>} />
        <Route path="search" element={<SearchProbe />} />
      </Route>
    </Routes>,
    { route, path: "/*", lang: "en" },
  );
}

describe("AppShell", () => {
  it("names every section, with an svg icon and no emoji", async () => {
    shellAt("/");
    expect(await screen.findAllByRole("link", { name: "Assistant" })).toHaveLength(2);
    const [sidebar] = screen.getAllByRole("navigation", { name: "Main sections" });
    const links = within(sidebar as HTMLElement).getAllByRole("link");
    expect(links.map((a) => a.textContent)).toEqual(["Home", "Search", "Assistant", "Movie DNA", "Watchlist"]);
    for (const link of links) {
      expect(link.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    }
  });

  // TZ 1.38: the AI-free web launch sets ASSISTANT_ENABLED=false; the entry goes from both bars.
  it.each([
    ["off", false],
    ["missing (an API from before the field)", undefined],
  ])("has no Assistant entry while the server's flag is %s", async (_, flag) => {
    me.mockResolvedValue(meWith(flag));
    shellAt("/");
    await waitFor(() => expect(me).toHaveBeenCalled());
    await screen.findByText("home");
    await waitFor(() => expect(sectionNames()).toEqual(["Home", "Search", "Movie DNA", "Watchlist"]));
    expect(screen.queryByRole("link", { name: "Assistant" })).toBeNull();
  });

  it("shows no Assistant entry while /me is loading, so it never flashes", () => {
    me.mockReturnValue(pending());
    shellAt("/");
    expect(sectionNames()).toEqual(["Home", "Search", "Movie DNA", "Watchlist"]);
  });

  it("has no Assistant entry when /me fails", async () => {
    me.mockRejectedValue(new ApiError(0, "offline"));
    shellAt("/");
    await waitFor(() => expect(me).toHaveBeenCalled());
    expect(screen.queryByRole("link", { name: "Assistant" })).toBeNull();
  });

  it("opens the search screen with what was typed in the pill", async () => {
    shellAt("/");
    const pill = screen.getByRole("search");
    await userEvent.type(within(pill).getByRole("searchbox", { name: "Film title" }), "heat{Enter}");
    expect(await screen.findByTestId("q")).toHaveTextContent("heat");
  });

  it("steps aside on the search screen, which has its own field", () => {
    shellAt("/search");
    expect(screen.queryByRole("search")).toBeNull();
  });

  it("fades a new page in as new content; the shell itself is not part of it", async () => {
    shellAt("/");
    const home = screen.getByText("home").closest(".page-enter");
    expect(home).not.toBeNull();
    // the navigation sits outside the fading content
    const [sidebar] = screen.getAllByRole("navigation", { name: "Main sections" });
    expect(home).not.toContainElement(sidebar as HTMLElement);

    await userEvent.click(within(sidebar as HTMLElement).getByRole("link", { name: "Search" }));
    const search = (await screen.findByTestId("q")).closest(".page-enter");
    expect(search).not.toBeNull();
    expect(search).not.toBe(home); // a new element: the fade runs again
  });
});
