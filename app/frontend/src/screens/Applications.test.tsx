import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import { resetConnectionForTests } from "../lib/core";
import { fakeCore, renderAt, summary } from "../test-utils";

const APPS = [
  summary("1", "Applied", "Applied", { company: "Ostra Logistics" }),
  summary("2", "Ghosted", "Acknowledged", { company: "Pinecrest Media" }),
  summary("3", "Rejected", "Interviewing", { company: "Fernway", channel: "referral", via: "Referral from Dana K.",
    closed_from_stage: "Interviewing" }),
  summary("4", "Interviewing", "Interviewing", { company: "Brightloom" }),
  summary("5", "Saved", "Saved", { company: "Quill Labs", applied_on: null }),
];

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
});

function tableCompanies() {
  const table = screen.getByRole("table", { name: "Applications" });
  return within(table).queryAllByRole("button").map((b) => b.querySelector("strong")?.textContent);
}

async function open() {
  fakeCore(structuredClone(APPS));
  renderAt("/applications");
  await screen.findByRole("table", { name: "Applications" });
}

test("header and funnel counts", async () => {
  await open();
  expect(screen.getByText(/5 in total: 4 applied, 1 saved, 0 recruiter approaches, 0 not pursued/)).toBeInTheDocument();
  const seg = screen.getByRole("button", { name: /^Interviewing: 1 now, 2 reached/ });
  expect(seg).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Ghosted 1/ })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Applications/ })).toHaveTextContent("5");
});

test("click a funnel stage to filter; switch to reached; All resets", async () => {
  await open();
  fireEvent.click(screen.getByRole("button", { name: /^Interviewing: / }));
  expect(tableCompanies()).toEqual(["Brightloom"]);
  fireEvent.click(screen.getByRole("button", { name: "Reached this stage" }));
  expect(tableCompanies()).toEqual(["Fernway", "Brightloom"]);
  fireEvent.click(screen.getByRole("button", { name: "All 5" }));
  expect(tableCompanies()).toHaveLength(5);
});

test("off-funnel chips and search filter the list; Clear filters resets", async () => {
  await open();
  fireEvent.click(screen.getByRole("button", { name: /Ghosted 1/ }));
  expect(tableCompanies()).toEqual(["Pinecrest Media"]);
  fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "dana" } });
  expect(tableCompanies()).toEqual(["Fernway"]);
  expect(screen.getByText("1", { selector: ".match-count strong" })).toBeInTheDocument();
});

test("closed stages show where they closed from", async () => {
  await open();
  const row = screen.getByText("Fernway").closest("tr")!;
  expect(within(row).getByText("from Interviewing")).toBeInTheDocument();
});

test("open details and move to the next stage", async () => {
  const { calls } = fakeCore(structuredClone(APPS));
  renderAt("/applications");
  fireEvent.click(await screen.findByText("Ostra Logistics"));
  const panel = await screen.findByRole("complementary");
  fireEvent.change(within(panel).getByLabelText("Next step"), { target: { value: "Screening" } });
  fireEvent.click(within(panel).getByRole("button", { name: "Save" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/applications/1/moves")).toBe(true));
  const move = calls.find((c) => c.path === "/api/applications/1/moves")!;
  expect(move.body).toEqual({ to_stage: "Screening", occurred_on: null, note: null, correction: false });
});

test("only allowed moves are offered; 'Fix a mistake' offers every stage as a correction", async () => {
  const { calls } = fakeCore(structuredClone(APPS));
  renderAt("/applications");
  fireEvent.click(await screen.findByText("Ostra Logistics"));
  const panel = await screen.findByRole("complementary");
  const options = () => within(panel).getAllByRole("option").map((o) => o.textContent);
  expect(options()).toEqual(["Choose…", "Move to Screening", "Withdraw (you said no or pulled out)", "Mark as Rejected"]);
  fireEvent.click(within(panel).getByRole("button", { name: "Fix a mistake…" }));
  expect(options()).toHaveLength(15); // Choose… + 14 other stages
  fireEvent.change(within(panel).getByLabelText("Correct the stage to"), { target: { value: "Saved" } });
  fireEvent.click(within(panel).getByRole("button", { name: "Save correction" }));
  await waitFor(() => expect(calls.find((c) => c.path.endsWith("/moves"))?.body).toMatchObject({ correction: true }));
});

test("add application: validation, then save", async () => {
  const { calls } = fakeCore(structuredClone(APPS));
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: "+ Add application" }));
  const dialog = screen.getByRole("dialog", { name: "Add application" });
  fireEvent.click(within(dialog).getByRole("button", { name: "Add application" }));
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Role is required.");
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Company is required.");

  fireEvent.change(within(dialog).getByLabelText("Company"), { target: { value: "Halden Labs" } });
  fireEvent.change(within(dialog).getByLabelText("Role"), { target: { value: "Senior Data Analyst" } });
  fireEvent.change(within(dialog).getByLabelText("Stage"), { target: { value: "Interviewing" } });
  expect(within(dialog).getByLabelText(/Date it reached Interviewing/)).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole("button", { name: "Add application" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  const post = calls.find((c) => c.method === "POST" && c.path === "/api/applications")!;
  expect(post.body).toMatchObject({ company: "Halden Labs", role_title: "Senior Data Analyst", stage: "Interviewing",
    channel: "job_board" });
});

test("agency recruiter who hasn't named the employer: company optional, agency required", async () => {
  fakeCore(structuredClone(APPS));
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: "+ Add application" }));
  const dialog = screen.getByRole("dialog");
  fireEvent.change(within(dialog).getByLabelText("Role"), { target: { value: "Product Analyst" } });
  fireEvent.change(within(dialog).getByLabelText("How you found it"), { target: { value: "recruiter" } });
  fireEvent.click(within(dialog).getByLabelText("An agency"));
  fireEvent.click(within(dialog).getByLabelText("They haven't named the employer yet"));
  expect(within(dialog).getByLabelText("Company (optional)")).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole("button", { name: "Add application" }));
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Agency name is required.");
  expect(within(dialog).getByRole("alert")).not.toHaveTextContent("Company is required.");
});

test("Saved asks for a date, not a date applied", async () => {
  fakeCore(structuredClone(APPS));
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: "+ Add application" }));
  const dialog = screen.getByRole("dialog");
  fireEvent.change(within(dialog).getByLabelText("Stage"), { target: { value: "Saved" } });
  expect(within(dialog).queryByLabelText("Date applied")).not.toBeInTheDocument();
  expect(within(dialog).getByLabelText("Date")).toBeInTheDocument();
});

test("Escape closes the form", async () => {
  fakeCore(structuredClone(APPS));
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: "+ Add application" }));
  fireEvent.keyDown(window, { key: "Escape" });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("export CSV downloads a file in the browser", async () => {
  fakeCore(structuredClone(APPS));
  const createObjectURL = vi.fn(() => "blob:x");
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }));
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: "Export CSV" }));
  expect(await screen.findByText("Exported 5 applications.")).toBeInTheDocument();
  expect(click).toHaveBeenCalled();
});

test("empty state invites you to add the first application", async () => {
  fakeCore([]);
  renderAt("/applications");
  expect(await screen.findByRole("button", { name: "+ Add your first application" })).toBeInTheDocument();
});
