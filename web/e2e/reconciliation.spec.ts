import { expect, test, type Page } from "@playwright/test";
import { resolve } from "node:path";
import { request as httpRequest } from "node:http";

const files = ["vendas", "pagamentos", "repasses"];
const reason =
  "Extrato fictício conferido. Diferença bruta registrada para verificação.";
const kpi = (page: Page, name: string) =>
  page.getByTestId("kpi-" + name).locator("dd");

async function upload(page: Page, status: number) {
  const response = page.waitForResponse(
    (r) => r.url().endsWith("/api/lotes") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Conciliar arquivos" }).press("Enter");
  const result = await response;
  expect(result.status(), await result.text()).toBe(status);
  return result.json();
}

async function fits(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
}

test("Entrada local protege origem e tamanho da requisição", async ({
  request,
}) => {
  const denied = await request.post("/api/lotes", {
    headers: { origin: "https://externo.invalid" },
  });
  expect(denied.status()).toBe(403);
  const large = await request.post("/api/lotes", {
    data: Buffer.alloc(3 * 1024 ** 2 + 65537),
  });
  expect(large.status()).toBe(413);
  expect((await large.json()).detail.code).toBe("REQUEST_SIZE");
  const chunked = await new Promise<number | undefined>((done, fail) => {
    const req = httpRequest(
      "http://127.0.0.1:3181/api/lotes",
      { method: "POST" },
      (res) => {
        res.resume();
        done(res.statusCode);
      },
    );
    req.on("error", fail);
    req.write(Buffer.alloc(3 * 1024 ** 2));
    req.end(Buffer.alloc(65537));
  });
  expect(chunked).toBe(413);
});

test("CSV inválido, lote A–H, reenvio, revisão por teclado e consulta mobile", async ({
  page,
}, info) => {
  const screenshot = async (name: string) => {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: info.outputPath(name + ".png"),
      fullPage: true,
      animations: "disabled",
    });
  };
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Arquivos do lote" }),
  ).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Ir para o conteúdo" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: "Carregar exemplos" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.locator('[name="vendas"]')).toBeFocused();
  await fits(page);
  for (const key of files) {
    await page
      .locator('[name="' + key + '"]')
      .setInputFiles(
        resolve(
          "../fixtures",
          key === "vendas" ? "invalidos" : "",
          key + ".csv",
        ),
      );
  }
  await upload(page, 422);
  await expect(page.getByRole("main").getByRole("alert")).toContainText(
    "vendas.csv · linha 2 · data_venda",
  );
  await screenshot("erro");
  await page
    .locator('[name="vendas"]')
    .setInputFiles(resolve("../fixtures/vendas.csv"));
  const batch = await upload(page, 201);
  await expect(
    page.getByRole("heading", { name: "Lote #" + batch.id }),
  ).toBeVisible();
  for (const [name, value] of Object.entries({
    cases: "8",
    matched: "1",
    divergent: "7",
    occurrences: "8",
    open: "8",
    reviewed: "0",
    gross_diff: "-R$ 15,00",
    net_diff: "-R$ 3,00",
  })) {
    await expect(kpi(page, name)).toHaveText(value);
  }
  await expect(page.locator("tbody tr")).toHaveCount(8);
  await screenshot("resumo");
  await page.getByRole("link", { name: "Importar CSVs" }).click();
  await page.getByRole("button", { name: "Carregar exemplos" }).click();
  await expect(page.getByText(/Exemplos selecionados/)).toBeVisible();
  const repeated = await upload(page, 200);
  expect(repeated.id).toBe(batch.id);
  expect(repeated.reused).toBe(true);
  await expect(page.getByText(/Lote já existente/)).toBeVisible();
  await page.getByLabel("Buscar por ID").fill("H");
  await page.getByLabel("Buscar por ID").press("Enter");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.getByRole("link", { name: "Abrir caso H" }).press("Enter");
  await expect(page.getByRole("heading", { name: "Caso H" })).toBeFocused();
  const gross = page.getByRole("article", { name: "Bruto divergente" });
  await expect(
    page.getByRole("article", { name: "Líquido divergente" }),
  ).toContainText("Aberta");
  await gross.getByLabel("Justificativa").fill(reason);
  await page.keyboard.press("Tab");
  await expect(
    gross.getByRole("button", { name: "Marcar como tratada" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Revisão registrada com sucesso.")).toBeVisible();
  await expect(gross).toContainText(reason);
  await page.reload();
  await expect(gross).toContainText(reason);
  await expect(gross).toContainText("operador-demo");
  await expect(gross).toContainText("UTC");
  await expect(kpi(page, "occurrences")).toHaveText("8");
  await expect(kpi(page, "open")).toHaveText("7");
  await expect(kpi(page, "reviewed")).toHaveText("1");
  await screenshot("revisao");
  await page.setViewportSize({ width: 390, height: 844 });
  await fits(page);
  await screenshot("mobile");
  await page.getByRole("link", { name: "Voltar para a fila" }).click();
  await page.getByLabel("Tipo de divergência").selectOption("BRUTO_DIVERGENTE");
  await page.getByLabel("Estado da revisão").selectOption("open");
  await page.getByRole("button", { name: "Filtrar" }).click();
  await expect(page.getByText(/Nenhum caso corresponde/)).toBeVisible();
  await page.getByLabel("Estado da revisão").selectOption("reviewed");
  await page.getByRole("button", { name: "Filtrar" }).click();
  await expect(page.getByRole("link", { name: "Abrir caso H" })).toBeVisible();
  await fits(page);
  await page.getByRole("link", { name: "Histórico de lotes" }).click();
  await expect(page.getByRole("article")).toHaveCount(1);
  await fits(page);
  await page.getByRole("link", { name: "Abrir lote " + batch.id }).click();
  await expect(kpi(page, "reviewed")).toHaveText("1");
  await page.getByRole("link", { name: "Importar CSVs" }).click();
  await fits(page);
  await screenshot("importacao-mobile");
});

test("Falha de comunicação informa o operador", async ({ page }) => {
  await page.route("**/api/lotes?*", (route) =>
    route.fulfill({
      status: 502,
      json: { detail: { message: "API indisponível. Tente novamente." } },
    }),
  );
  await page.goto("/?tela=historico");
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "API indisponível. Tente novamente.",
  );
});
