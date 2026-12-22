import type { NextConfig } from "next";
import { copyFileSync, mkdirSync } from "node:fs";

mkdirSync("public/exemplos", { recursive: true });
for (const name of ["vendas", "pagamentos", "repasses"]) {
  copyFileSync(`../fixtures/${name}.csv`, `public/exemplos/${name}.csv`);
}

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  devIndicators: false,
};

export default config;
