import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import { resetConnectionForTests } from "../lib/core";
import { fakeCore, renderAt, summary } from "../test-utils";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
});

const manual = summary("a1", "Screening", "Screening", { company: "Quarry Health", role_title: "Analytics Lead" });
const fromEmail = summary("a2", "Rejected", "Acknowledged", { company: "Quarryhealth", role_title: "Unknown role" });
const other = summary("a3", "Applied", "Applied", { company: "Brightloom", role_title: "Analyst" });

test("suggested duplicates: review, choose names, merge", async () => {
  const { calls, duplicates } = fakeCore([manual, fromEmail, other]);
  duplicates.push({ ids: ["a1", "a2"], keep: "a1", reasons: ["same company, one role unknown"],
    applications: [manual, fromEmail] });
  renderAt("/applications");
  expect(await screen.findByText("1 possible duplicate")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Review" }));

  const dialog = screen.getByRole("dialog", { name: /Merge 2 applications/ });
  expect(dialog).toHaveTextContent("same company, one role unknown");
  expect(within(dialog).getByRole("radio", { name: /Quarry Health — Analytics Lead/ })).toBeChecked();
  expect(within(dialog).getByLabelText("Company name")).toHaveValue("Quarry Health");
  expect(within(dialog).queryByLabelText("Role")).not.toBeInTheDocument(); // "Unknown role" isn't a choice

  fireEvent.click(within(dialog).getByRole("button", { name: "Merge" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/applications/a1/merge")).toBe(true));
  expect(calls.find((c) => c.path === "/api/applications/a1/merge")!.body).toEqual({
    merge_ids: ["a2"], company: "Quarry Health", role_title: null,
  });
  expect(await screen.findByText(/Merged 2 applications into one/)).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByText("1 possible duplicate")).not.toBeInTheDocument());
});

test("not the same: never suggested again", async () => {
  const { calls, duplicates } = fakeCore([manual, fromEmail]);
  duplicates.push({ ids: ["a1", "a2"], keep: "a1", reasons: ["same company and role"], applications: [manual, fromEmail] });
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: "Review" }));
  fireEvent.click(screen.getByRole("button", { name: "Not the same" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(calls.find((c) => c.path === "/api/applications/not-duplicates")!.body).toEqual({ ids: ["a1", "a2"] });
});

test("merge with… from an application", async () => {
  const { calls } = fakeCore([manual, fromEmail, other]);
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: /Brightloom/ }));
  fireEvent.click(await screen.findByRole("button", { name: "Merge with…" }));
  const picker = screen.getByRole("dialog", { name: "Merge with…" });
  fireEvent.change(within(picker).getByLabelText("Search"), { target: { value: "quarry" } });
  expect(within(picker).getAllByRole("checkbox")).toHaveLength(2);
  fireEvent.click(within(picker).getByRole("checkbox", { name: /Quarry Health — Analytics Lead/ }));
  fireEvent.click(within(picker).getByRole("button", { name: "Next" }));

  const dialog = screen.getByRole("dialog", { name: /Merge 2 applications/ });
  fireEvent.click(within(dialog).getByRole("radio", { name: /Quarry Health — Analytics Lead/ })); // keep the other one
  fireEvent.change(within(dialog).getByLabelText("Role"), { target: { value: "Analyst" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Merge" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/applications/a1/merge")).toBe(true));
  expect(calls.find((c) => c.path === "/api/applications/a1/merge")!.body).toMatchObject({
    merge_ids: ["a3"], role_title: "Analyst",
  });
});
