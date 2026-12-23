import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { renderWithProviders, TEST_SESSION } from "../test/utils";
import Profile, { About, TMDB_LOGO } from "./Profile";

const ROUTE = { route: "/profile", path: "/profile" };

describe("Profile — language", () => {
  afterEach(() => localStorage.clear());

  /** Waits for the signed-in session, so no state update lands after the test. */
  async function signedIn() {
    await screen.findByText(TEST_SESSION.email ?? "");
  }

  it("offers English, O'zbek and Русский in that order, English chosen", async () => {
    renderWithProviders(<Profile />, { ...ROUTE, lang: "en" });
    await signedIn();
    const group = screen.getByRole("group", { name: "Language" });
    const buttons = within(group).getAllByRole("button");
    expect(buttons.map((b) => b.textContent)).toEqual(["English", "O'zbek", "Русский"]);
    expect(buttons.map((b) => b.getAttribute("aria-pressed"))).toEqual(["true", "false", "false"]);
    expect(buttons.map((b) => b.getAttribute("lang"))).toEqual(["en", "uz", "ru"]);
  });

  it("switches the interface and remembers the choice", async () => {
    renderWithProviders(<Profile />, { ...ROUTE, lang: "en" });
    await signedIn();
    await userEvent.click(screen.getByRole("button", { name: "Русский" }));

    expect(screen.getByRole("heading", { level: 1, name: "Профиль" })).toBeInTheDocument();
    const group = screen.getByRole("group", { name: "Язык" });
    expect(within(group).getByRole("button", { name: "Русский" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(localStorage.getItem("mm.lang")).toBe("ru");
  });

  it("shows the language names the same way in Uzbek", async () => {
    renderWithProviders(<Profile />, { ...ROUTE, lang: "uz" });
    await signedIn();
    const group = screen.getByRole("group", { name: "Til" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual([
      "English",
      "O'zbek",
      "Русский",
    ]);
  });
});

// F9a: TMDB's logo, unmodified, next to the exact notice (docs/legal.md §1; the file and its
// path are pinned by services/api/tests/unit/test_attribution.py).
describe("About — TMDB attribution", () => {
  it("shows TMDB's logo, the notice and the link", () => {
    renderWithProviders(<About />, { lang: "en" });
    const section = screen.getByRole("region", { name: "About" });
    const logo = within(section).getByRole("img", { name: "TMDB" });
    expect(logo).toHaveAttribute("src", TMDB_LOGO);
    expect(TMDB_LOGO).toBe("/tmdb-logo-blue-short.svg");
    expect(
      within(section).getByText(
        "This product uses the TMDB API but is not endorsed or certified by TMDB.",
      ),
    ).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "The Movie Database (TMDB)" })).toHaveAttribute(
      "href",
      "https://www.themoviedb.org/",
    );
  });
});
