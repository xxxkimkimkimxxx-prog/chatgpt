/** Print the same concise daily report as the management dashboard. */
import { readFile } from "node:fs/promises";
import { loadDaytradeRecap, recapMarkdown } from "../management/daytrade-recap.js";

const root = new URL("../../", import.meta.url);
const recap = await loadDaytradeRecap(async path => {
  try {
    return JSON.parse(await readFile(new URL(path, root), "utf8"));
  } catch (error) {
    if (error.code === "ENOENT") return null;
    throw error;
  }
});
if (recap) console.log(recapMarkdown(recap, "https://xxxkimkimkimxxx-prog.github.io/chatgpt/"));
else {
  console.log("当日の候補と仮説を確認できる記録がありません。");
  process.exitCode = 1;
}
