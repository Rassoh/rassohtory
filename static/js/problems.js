// Says in one sentence what went wrong in the player's code on the desk.

export const BROKEN = { syntax_error: "Python couldn't read it", missing_function: "The function is missing", pending: "It isn't written yet",
  timeout: "It ran out of time", runtime_error: "It raised an error", invalid_output: "The desk can't use what it returned", crashed: "It stopped without an answer",
  missing_input: "It wants something the desk can't give it" };
const PARTS = { line: "Your line", strategy: "Your strategy", quotes: "Your quotes", filter: "Your duplicate filter", limiter: "Your order limiter", fees: "Your fee calculator",
  risk: "Your risk guard", pulled: "Your pulled price", heavier: "Your book gauge", stretch: "Your stretch gauge",
  plan: "Your order plan", work: "Your code", pricer: "Your option pricer", hedge: "Your hedge", scanner: "Your gap scanner", chase: "Your code" };

// What went wrong, in one sentence, for whichever of the player's files stopped.
export const explain = (problem) => `${PARTS[problem.part] || "Your code"} stopped. ${BROKEN[problem.status] || "Something went wrong"}${
  problem.where ? ` ${problem.where}` : ""}${problem.message ? `: ${problem.message}` : "."}${problem.line ? ` Line ${problem.line}.` : ""}`;
