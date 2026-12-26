import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { DATA_CATALOG, DATA_ENDPOINTS, dataCatalogJson, llmsText } from './catalog';
import { canonicalUrl, PUBLIC_ORIGIN } from './seo';

const contractPath = resolve(import.meta.dirname, '../../../tests/contract/payload.json');
const contract = JSON.parse(readFileSync(contractPath, 'utf8')) as Record<
	string,
	Record<string, unknown>
>;

describe('machine-readable discovery catalog', () => {
	it('resolves every endpoint under the public data origin with unique ids', () => {
		const ids = DATA_ENDPOINTS.map((endpoint) => endpoint.id);
		expect(new Set(ids).size).toBe(DATA_ENDPOINTS.length);
		for (const endpoint of DATA_ENDPOINTS) {
			expect(endpoint.path.startsWith('data/')).toBe(true);
			expect(endpoint.url).toBe(`${PUBLIC_ORIGIN}/${endpoint.path}`);
		}
	});

	it('marks every LLM usage and semantic endpoint as unvalidated', () => {
		const modelEndpoints = DATA_ENDPOINTS.filter(
			(endpoint) =>
				endpoint.path.startsWith('data/usage/') || endpoint.path.startsWith('data/semantic/')
		);
		expect(modelEndpoints.length).toBeGreaterThanOrEqual(4);
		for (const endpoint of modelEndpoints) {
			expect(endpoint.validated).toBe(false);
			expect(endpoint.epistemic_layer).not.toBe('computed_from_record');
			expect(endpoint.caveat).toBeTruthy();
		}
	});

	it('names the corpus authors accurately and stays aligned with the payload contract', () => {
		expect(DATA_CATALOG.corpus.authors).toBe('Takuto Sakamoto & Tomoyuki Matsuoka');
		const byPath = new Map(
			DATA_ENDPOINTS.map((endpoint) => [endpoint.path.replace(/^data\//, ''), endpoint])
		);
		// Every non-parametric JSON endpoint in the pipeline contract is catalogued
		// with top-level key_fields that the contract actually ships (except
		// row-oriented summaries like meetings.json and usage/occurrences.json
		// that list item-level fields).
		const rowDescribed = new Set(['meetings.json', 'usage/occurrences.json']);
		for (const [contractKey, schema] of Object.entries(contract)) {
			if (contractKey.startsWith('kwic/') && contractKey !== 'kwic/index.json') continue;
			if (contractKey.startsWith('speeches/')) continue;
			const endpoint = byPath.get(contractKey);
			expect(endpoint, `catalog is missing contract endpoint ${contractKey}`).toBeDefined();
			if (!endpoint || rowDescribed.has(contractKey)) continue;
			for (const field of endpoint.key_fields) {
				expect(
					field in schema,
					`catalog endpoint ${endpoint.id} lists key_field "${field}" absent from ${contractKey}`
				).toBe(true);
			}
		}
	});

	it('serialises valid JSON containing the corpus DOI and epistemic rules', () => {
		const parsed = JSON.parse(dataCatalogJson());
		expect(parsed.corpus.doi).toBe('10.7910/DVN/CKPTRB');
		expect(parsed.corpus.version).toBe('6.0');
		expect(parsed.epistemic_rules.length).toBeGreaterThanOrEqual(4);
		expect(parsed.endpoints.length).toBe(DATA_CATALOG.endpoints.length);
	});

	it('produces llms.txt pointing to the data catalogue, manifest, and MCP docs', () => {
		const text = llmsText();
		expect(text).toContain(canonicalUrl('/data-catalog.json'));
		expect(text).toContain(`${PUBLIC_ORIGIN}/data/manifest.json`);
		expect(text).toContain('UNVALIDATED PREVIEW');
		expect(text).toContain('docs/MCP.md');
	});
});
