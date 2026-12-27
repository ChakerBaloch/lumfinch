// Reaches Google Sheets through Google's own MCP server. Google requires this of tools that are driven by an AI:
// https://workspace.google.com/terms/ai-tools/ and https://developers.google.com/workspace/guides/mcp-elicitation
//
// The Python code speaks the language of the Sheets API; the two requests that it needs are translated here. Before a change, for
// example to a shared sheet, Google may want the person's approval. `approve` shows Google's own question and gives back the choice.
const SERVER = "https://sheetsmcp.googleapis.com/mcp/v1", SHEETS = "https://sheets.googleapis.com/v4/spreadsheets/";
const PROTOCOL = "2026-07-28", ROUNDS = 3, SECONDS = 60;
export const DECLINED = 499, BLOCKED = 451;     // the person said no; the organization does not allow it

// "sheets(properties,data.rowData.values(a,b))" as the list of full paths that the server expects.
export function paths(mask) {
  const found = [], open = [""];
  for (const [, word, sign] of mask.matchAll(/([^(),]*)([(),]|$)/g)) {
    if (sign === "(") open.push(`${open.at(-1)}${word}.`);
    else if (word) found.push(open.at(-1) + word);
    if (sign === ")") open.pop();
  }
  return found;
}

function translate(method, url, body, sheet) {
  if (!url.startsWith(SHEETS + sheet)) throw new Error("only the sheet of this request can be reached");
  const rest = url.slice(SHEETS.length + sheet.length), spreadsheetId = sheet;
  if (method === "POST" && rest === ":batchUpdate") return ["update_spreadsheet", { spreadsheetId, requests: JSON.parse(body).requests }];
  if (method !== "GET" || !/^(\?|$)/.test(rest)) throw new Error("this request has no counterpart at Google's server");
  const asked = new URLSearchParams(rest), ranges = asked.getAll("ranges");
  return ["get_spreadsheet", { spreadsheetId, includeGridData: asked.get("includeGridData") === "true",
    ...(ranges.length ? { ranges } : {}), ...(asked.has("fields") ? { fields: paths(asked.get("fields")) } : {}) }];
}

async function call(name, params, token) {
  const r = await fetch(SERVER, {
    method: "POST", signal: AbortSignal.timeout(SECONDS * 1000), credentials: "omit",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", Accept: "application/json, text/event-stream",
      "Accept-Language": navigator.language, "MCP-Protocol-Version": PROTOCOL, "Mcp-Method": "tools/call", "Mcp-Name": name },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, ...params, _meta: {
      "io.modelcontextprotocol/protocolVersion": PROTOCOL,
      "io.modelcontextprotocol/clientInfo": { name: "Lumfinch", version: "0.1.0" },
      "io.modelcontextprotocol/clientCapabilities": { elicitation: { form: {} } },
    } } }),
  });
  const text = await r.text(), events = /event-stream/.test(r.headers.get("Content-Type"));
  const answers = (events ? text.split("\n").filter((x) => x.startsWith("data:")).map((x) => x.slice(5)) : [text]).map((x) => {
    try { return JSON.parse(x); } catch { return {}; }
  });
  return { status: r.status, ...(answers.find((x) => x.result || x.error) ?? {}) };
}

function refusal({ status, result, error }) {
  const more = result?._meta?.["google.com/error"], reason = more?.details?.find((d) => d.reason)?.reason;
  const message = more?.message ?? error?.message ?? result?.content?.find((c) => c.text)?.text ?? "unexpected response";
  const code = reason === "UserDeniedAction" ? DECLINED
    : reason === "AdminPolicyBlock" || /administrator has blocked/i.test(message) ? BLOCKED
    : status >= 400 ? status : more?.code >= 400 ? more.code
    : /not found/i.test(message) ? 404 : /permission/i.test(message) ? 403 : /quota|rate limit/i.test(message) ? 429 : 400;
  return [code, JSON.stringify({ error: { message } })];
}

// Google's question, in the form that the panel shows.
function question(requests) {
  const [key, asked] = Object.entries(requests ?? {}).find(([, x]) => x.method === "elicitation/create" && x.params?.mode === "form") ?? [];
  const [field, about] = Object.entries(asked?.params.requestedSchema?.properties ?? {})[0] ?? [];
  if (!about?.enum?.length) return null;
  return { key, field, message: asked.params.message ?? "", title: about.title ?? "Allow this?",
    choices: about.enum.map((value, i) => ({ value, label: about.enumNames?.[i] ?? value })) };
}

// Like a request to the Sheets API: resolves to [status, text]. Status 0 means that no answer came back.
export async function sheets({ method, url, body, sheet, token, approve }) {
  const [name, args] = translate(method, url, body, sheet);
  let more = {};
  for (let n = 0; n <= ROUNDS; n++) {
    let answer;
    try {
      answer = await call(name, { arguments: args, ...more }, token());
    } catch {
      return [0, ""];
    }
    const { status, result, error } = answer;
    if (status >= 400 || error || !result || result.isError) return refusal(answer);
    if (result.resultType !== "input_required") {
      try {
        const found = result.structuredContent ?? JSON.parse(result.content.find((c) => c.type === "text").text);
        return [200, JSON.stringify(found.content ?? found)];
      } catch {
        return [0, ""];
      }
    }
    const ask = question(result.inputRequests);
    if (!ask) return [400, JSON.stringify({ error: { message: "Google asked something that Lumfinch does not understand" } })];
    const choice = await approve(ask);
    if (!ask.choices.some((c) => c.value === choice) || choice.startsWith("DENY")) return [DECLINED, JSON.stringify({ error: { message: "declined" } })];
    more = { requestState: result.requestState, inputResponses: { [ask.key]: { action: "accept", content: { [ask.field]: choice } } } };
  }
  return [DECLINED, JSON.stringify({ error: { message: "Google kept asking for approval" } })];
}
