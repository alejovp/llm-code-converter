// PreToolUse hook: only allows Edit/Write on the paths passed as arguments.
// An argument ending in "/" allows everything inside that directory;
// otherwise it allows that exact file. Paths are relative to the project root.
//   node allow-paths.js specs/        -> planner
//   node allow-paths.js MEMORY.md     -> coordinator
// Exit code 2 blocks the tool call and shows stderr to the agent.
const path = require("path");

const allowed = process.argv.slice(2);
let input = "";
process.stdin.on("data", (chunk) => (input += chunk));
process.stdin.on("end", () => {
    let filePath;

    try {
        filePath = JSON.parse(input).tool_input?.file_path;
    } catch {
        console.error("allow-paths hook: could not parse tool input");
        process.exit(2);
    }

    if (!filePath) process.exit(0);

    const root = process.env.CLAUDE_PROJECT_DIR || process.cwd();
    const target = path.resolve(root, filePath);

    const ok = allowed.some((entry) => {
        const resolved = path.resolve(root, entry);
        return entry.endsWith("/")
            ? target.startsWith(resolved + path.sep)
            : target === resolved;
    });

    if (ok) process.exit(0);

    console.error(`Blocked: this agent can only write to ${allowed.join(", ")} (tried ${filePath}).`);
    process.exit(2);
});