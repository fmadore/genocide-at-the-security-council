<script lang="ts">
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { resolve } from '$app/paths';
	import { count, decimal, matchedOn, percent } from '#lib/format.js';
	import { decadeShare } from '#lib/overview.js';
	import PageMeta from '#lib/PageMeta.svelte';
	import { PAGE_METADATA, PUBLIC_ORIGIN } from '#lib/seo.js';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	const REPO = 'https://github.com/fmadore/genocide-at-the-security-council';

	const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);
	const procedural = (decade: number) =>
		decadeShare(data.series, 'genocide', decade)?.procedural ?? 0;
	const totals = $derived({
		speeches: sum(data.series.corpus.speeches),
		words: sum(data.series.corpus.words),
		meetings: sum(data.series.corpus.meetings)
	});

	const lines = $derived(data.kwic.terms.reduce((a, t) => a + t.count, 0));
	const longSentences = $derived(data.kwic.terms.reduce((a, t) => a + t.long_sentences, 0));

	/**
	 * The ledger. Each row names a step, what it establishes, the artefact it
	 * leaves behind, and the state of that artefact — including the three steps
	 * that are built and deliberately not adopted, because a pipeline that omits
	 * its unused halves from its own accounting is not an accounting.
	 *
	 * `state` is the claim a reader should hold this site to. `Verified` means
	 * the step asserts its own output and the assertions pass in CI; it does not
	 * mean a person has read the result. `Experimental` is weaker than any of
	 * the other three and is its own state for that reason: the step ran and its
	 * output is on the site, but what it produced is a model's reading rather
	 * than a measurement, and no human has yet checked any of it.
	 */
	type State = 'verified' | 'open' | 'unadopted' | 'experimental';

	const steps: {
		id: string;
		does: string;
		checks: string;
		artefact: string;
		state: State;
		says: string;
	}[] = [
		{
			id: '01_build_parquet.py',
			does: 'Combines the published speech and meeting tables.',
			checks: 'Checks identifiers, dates, row totals and links between the two tables.',
			artefact: 'speeches.parquet',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '02_normalise.py',
			does: 'Prepares speech text and records speaker affiliations and Council membership.',
			checks: 'Retains the source categories; unknown delivery language remains unknown.',
			artefact: 'speeches_normalised',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '03_lexicon.py',
			does: 'Finds the words and phrases on the search list in speech bodies.',
			checks:
				'Tests patterns against examples. The separate sample for checking matches by hand is still awaiting review.',
			artefact: 'speeches_flagged',
			state: 'open',
			says: 'Human review pending'
		},
		{
			id: '04_series.py',
			does: 'Calculates counts and rates over time, monthly patterns and possible changes in rates.',
			checks:
				'Checks speech and word totals; compares constant-rate and split-rate models. Historical reference dates are supplied separately.',
			artefact: 'series/*.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '05_lexical.py',
			does: 'Compares nearby words, vocabulary in matched speeches and terms found in the same speech.',
			checks:
				'Merges overlapping word windows. Applies frequency and G² thresholds, records spread across speeches and repeats random matching.',
			artefact: 'lexical/*.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '06_embed.py',
			does: 'Uses a language model to represent each speech numerically for similarity comparisons.',
			checks:
				'Records the model revision and checks that embeddings correspond to the speech texts. Step 21 uses these embeddings for the semantic map.',
			artefact: 'embeddings',
			state: 'experimental',
			says: 'Model-based'
		},
		{
			id: '07_topics.py',
			does: 'Compares methods for grouping speeches by theme.',
			checks:
				'Topic groups are not presented in this dashboard. Their interpretation requires separate assessment.',
			artefact: 'topics/*.json',
			state: 'unadopted',
			says: 'Not displayed'
		},
		{
			id: '08_kwic.py',
			does: 'Builds passages with the matched term, surrounding text and full sentence.',
			checks: 'Checks that passage totals reproduce the occurrence counts.',
			artefact: 'kwic/*.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '09_export_speeches.py',
			does: 'Prepares full meeting records and the three reading sets.',
			checks:
				'Checks speech totals and the positions of highlighted matches against the source tables.',
			artefact: 'speeches/*.json.gz; scopes.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '10_lemmatise.py',
			does: 'Groups word forms, such as crime and crimes, under a common form.',
			checks:
				'The displayed lexical tables use separate word forms; this optional analysis is not used in those tables.',
			artefact: 'lemmas.parquet',
			state: 'unadopted',
			says: 'Not displayed'
		},
		{
			id: '11_countries.py',
			does: 'Calculates speaker counts, rates and membership breakdowns.',
			checks:
				"Rates use each affiliation's own speech totals; rates below the declared minimum are withheld. Map positions identify affiliations.",
			artefact: 'countries/countries.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '12_speaker_keyness.py',
			does: "Compares a delegation's vocabulary with that of other speakers.",
			checks:
				'Matches on year, agenda and speaker group; reports coverage and variation across repeated draws of comparison speeches.',
			artefact: 'countries/speaker_keyness.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '13_gold_sample.py',
			does: 'Selects passages for independent coding by two human readers.',
			checks:
				"Stores the sample, each coder's decisions and any later resolution of disagreements separately. The Usage page reports coding progress.",
			artefact: 'annotations/genocide/annotations.csv',
			state: 'open',
			says: 'Human review pending'
		},
		{
			id: '14_llm_annotate.py',
			does: 'Asks a language model which case a mention refers to and what position the speaker expresses.',
			checks:
				'Requires valid categories and a quotation present in the speech. Records the model and instructions. These checks cannot establish that a label is correct.',
			artefact: 'model_annotations/genocide/runs/*/annotations.jsonl',
			state: 'experimental',
			says: 'Model-based'
		},
		{
			id: '15_usage.py',
			does: 'Summarises model labels by delegation, case and position.',
			checks:
				'Reports excluded occurrences, withheld shares and available comparisons with other model runs or human coding.',
			artefact: 'usage/*.json',
			state: 'experimental',
			says: 'Model-based'
		},
		{
			id: '17_frames.py',
			does: 'Identifies recurring phrase patterns around genocide using written rules.',
			checks:
				'Assigns the first matching pattern in a fixed order and retains unmatched occurrences as a separate category.',
			artefact: 'frames/frames.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '18_lexical_robustness.py',
			does: 'Tests how stable the matched genocide keyword table is across repeated comparison draws and when each meeting is dropped in turn.',
			checks:
				'Diagnostic check run alongside step 05; writes beside the published tables without replacing them.',
			artefact: 'lexical_robustness/*.json',
			state: 'unadopted',
			says: 'Not displayed'
		},
		{
			id: '19_extended_robustness.py',
			does: 'Estimates uncertainty intervals by resampling whole meetings for matched keywords, nearby words and speaker vocabulary profiles.',
			checks: 'Diagnostic stability check run separately from the release build.',
			artefact: 'extended_robustness/*.json',
			state: 'unadopted',
			says: 'Not displayed'
		},
		{
			id: '20_actor_year.py',
			does: 'Calculates each source affiliation’s annual counts and rates, withheld below the declared minimum.',
			checks:
				'Applies the same minimum speech threshold as step 11 and exports annual tables for each affiliation.',
			artefact: 'actor_year/*.json',
			state: 'verified',
			says: 'Automatic checks'
		},
		{
			id: '21_semantic_map.py',
			does: 'Places speech embeddings on a two-dimensional map and lists related speeches.',
			checks:
				'Checks the data against the corpus; measures map distortion and compares approximate similarity search with exact search.',
			artefact: 'semantic/*.json',
			state: 'experimental',
			says: 'Model-based'
		},
		{
			id: '22_institutional.py',
			does: 'Separates UN offices, compares meeting outcomes and Presidency rates, tracks other atrocity terms used inside genocide meetings, checks scanning-error rates by decade and groups agenda wording into standardised topics.',
			checks:
				'Uses fixed rules on existing corpus fields, with meeting-adjusted 95% intervals and same-year Presidency comparisons.',
			artefact: 'institutional/institutional.json',
			state: 'verified',
			says: 'Automatic checks'
		}
	];

	const ocr = $derived(data.institutional.ocr_quality);
</script>

<PageMeta meta={PAGE_METADATA['/methods/']} />

<article class="prose">
	<h1>Methods</h1>
	<p class="standfirst">
		This dashboard studies how the vocabulary of genocide appears in English Security Council
		records. It combines word counts, statistical comparisons and language-model analyses. Use the
		figures to identify patterns, then read the speeches to interpret them.
	</p>

	<h2>The speech collection</h2>
	<p>
		The source is <a href="https://doi.org/10.7910/DVN/CKPTRB">The UNSC Meetings and Speeches</a> by
		Sakamoto and Matsuoka, Harvard Dataverse v6.0. The working collection contains {count(
			totals.speeches
		)} speeches from {count(totals.meetings)} meeting records and {count(totals.words)} words. The source
		covers 17 January 1946 to 23 June 2026. Here, <em>corpus</em> means this collection of texts.
	</p>
	<p>
		The transcripts are in English, including translations. The dataset does not reliably identify
		the language actually spoken. Results therefore concern the English records. Scanning errors,
		missing metadata and the source's division of records into speeches can affect the analysis.
	</p>

	<!-- The limits that apply to every count on the site, from docs/CORPUS.md
	     ("Limitations that must remain visible") and docs/CLAIMS.md. The two
	     meeting-record figures are the source's and do not travel in the
	     payload, so they are written here as CORPUS.md states them. -->
	<h2 id="limits">What this record is not</h2>
	<p>
		<strong>Not the words spoken.</strong> For speakers who used French, Russian, Chinese, Arabic or
		Spanish, <em>genocide</em> in the English record is the word a UN interpreter or translator chose,
		not necessarily their own. Keep this in mind when comparing delegations: part of a difference between
		them may lie in translation.
	</p>
	<p>
		<strong>Not every meeting.</strong> Informal consultations are not meetings of the Council and leave
		no verbatim record, so nothing said in them is counted. Of the 10,636 meeting records in the source,
		717 hold no speeches; 690 of them are closed meetings. Only meetings with speeches enter the counts.
	</p>
	<p>
		<strong>Not a complete count.</strong> The text comes from scanned records. Scanning can damage a
		word, and a damaged word is not counted, so every count is a minimum. Actual scanning accuracy has
		not been measured against page images, so more mentions may be missed in earlier decades; the table
		below tracks common scanning errors decade by decade.
	</p>
	<p>
		<strong>Not yet checked by hand.</strong> No term on the search list has a measured precision: nobody
		has yet read a sample of its matches to see how many are real uses. How many real uses the patterns
		miss has not been estimated either.
	</p>

	{#if ocr.decades.length}
		<h3 id="ocr-proxy">Scanning-error check by decade</h3>
		<p>
			To gauge historical scan quality (<code>22_institutional.py</code>), each decade's text is
			checked for three common scanning errors: digits mixed into words (such as
			<code>1anguage</code>), long strings of consonants without vowels, and single letters
			separated by spaces. Counts are reported per 10,000 words and compared with the
			{ocr.baseline_decade ?? 2020}s. These figures track visible scanning errors rather than
			directly measuring missed occurrences of <em>genocide</em>.
		</p>
		<ScrollRegion label="Scanning errors by decade">
			<table class="ocr-table">
				<thead>
					<tr>
						<th scope="col">Decade</th>
						<th scope="col" class="num">Speeches</th>
						<th scope="col" class="num">Words</th>
						<th scope="col" class="num">Errors / 10k words</th>
						<th scope="col" class="num">Ratio to {ocr.baseline_decade ?? 2020}s</th>
						<th scope="col" class="num">Digit-letter errors / 10k</th>
					</tr>
				</thead>
				<tbody>
					{#each ocr.decades as row (row.decade)}
						<tr>
							<th scope="row">{row.decade}s</th>
							<td class="num">{count(row.speeches)}</td>
							<td class="num">{count(row.tokens)}</td>
							<td class="num">{decimal(row.combined_noise_per_10k)}</td>
							<td class="num">
								{row.ratio_to_latest == null ? '—' : `${decimal(row.ratio_to_latest)}×`}
							</td>
							<td class="num">{decimal(row.digit_letter_per_10k)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
	{/if}

	<h2 id="provenance">Where the results come from</h2>
	<p>
		<strong>Computed from the record</strong> identifies counts or calculations based on text and
		metadata. <strong>Model-derived · experimental</strong> identifies results based on a language
		model, including similarity embeddings and classifications of passages.
		<strong>Computed and model-derived</strong> combines the two, for example a concordance filtered by
		a model-assigned case.
	</p>
	<p>
		These labels identify the method, not its accuracy. Each figure names its source files and
		offers available downloads. Navigation labels cover the methods a page can use; a figure's label
		reflects its own sources.
	</p>

	<h2>Reading counts and rates</h2>
	<h3 id="rates">What is being counted?</h3>
	<p>
		An <strong>occurrence</strong> is one match for a search term. A speech repeating the term ten
		times contributes ten occurrences but only one <strong>speech using the term</strong>. The
		<strong>share of speeches</strong>
		divides speeches with a match by all speeches in the relevant year, period or speaker's record.
		<strong>Occurrences per 100,000 words</strong> divides matches by the number of words, then multiplies
		by 100,000.
	</p>
	<p>
		Rates help compare periods or delegations that produced different amounts of speech. They do not
		adjust for differences in agenda, speaking opportunities or the political meaning of a passage.
		Figures state the speech or word totals behind each rate and any minimum count required to
		display it. A withheld rate is not zero.
	</p>
	<p>
		The reading-set selector identifies speeches containing <em>genocid*</em>, speeches containing
		that term or related atrocity vocabulary, or all speeches in meetings where <em>genocid*</em> appears.
		It affects the figures labelled as reading-set summaries and the reader's membership markers. Other
		charts and concordance results use their own filters.
	</p>

	<h3 id="procedural-turns">Procedural turns</h3>
	<p>
		Much of the record is the presidency running the meeting: giving the floor, thanking a speaker,
		calling a vote. These turns almost never use the word, and their part of the record has changed: {percent(
			procedural(1980)
		)} of speeches in the 1980s, {percent(procedural(2020))} in the 2020s. A share over all speeches therefore
		rises when procedure shrinks, even if nobody uses the word more.
	</p>
	<p>
		The site gives the share both ways. Yearly figures count all speeches unless they say otherwise.
		Comparisons between decades leave out the turns the source marks as procedural, and let you
		count them again.
	</p>

	<h3 id="word-list">Search terms and word families</h3>
	<p>
		The search list is defined in <code>config/lexicon.yml</code>. Its patterns include spelling
		variants: <code>genocid*</code>, for example, captures forms such as <em>genocide</em>,
		<em>genocidal</em> and <em>genocides</em>. This word-family count is the default across the
		overview, chronology and actors pages. It appears in {percent(
			sum(data.series.terms.genocide!.speeches) / totals.speeches
		)} of speeches.
	</p>
	<p>
		Terms are grouped into families, called <em>registers</em>, such as legal, preventive or
		commemorative language. These are research choices used to organise and colour the interface.
		They do not classify a speech's purpose, and the term charts show individual terms separately. A
		match alone cannot establish that a speaker alleged, endorsed or denied genocide.
	</p>

	<h3 id="change-points">Testing for a change over time</h3>
	<p>
		The change-point test compares one constant rate with two rates separated at a candidate date.
		It searches the allowed dates and reports the best split. Speech shares use a binomial model;
		occurrence counts use a Poisson model with word totals to account for speech volume.
	</p>
	<p>
		The search is repeated {count(data.breaks.inference.trials)} times under a no-change model. {#if data.breaks.inference.null === 'meeting_block_permutation'}Whole
			meetings are reassigned between years, keeping speeches within a meeting together. This
			accounts for shared debate context. The independent-speech result is also shown for
			comparison.{/if} The p-value measures how often the no-change procedure produces a contrast at least
		as strong as the observed one. It is not the probability that a historical explanation is true.
	</p>
	<p>
		A split is accepted below {percent(data.breaks.inference.per_test_alpha)}. This threshold
		accounts for multiple tests ({data.breaks.inference.correction}). Each side must span at least {data
			.breaks.parameters.min_size} periods. An accepted split summarises a statistical difference; an
		unaccepted one means insufficient evidence under this test. Historical reference dates provide context,
		not causal evidence. The second change-point method is exploratory.
	</p>
	<!-- Two methods, named figure by figure, so that this page and the
	     Chronology say the same thing about the band (review of 8 October
	     2026, A4). The band follows `bandBounds` in `#lib/chronology`. -->
	<p>
		Two kinds of 95% interval accompany shares on this site. On the Chronology, the
		share-of-speeches lines in <em>The word list over time</em> sit in a band that is the wider of a
		Wilson interval and one from <strong>resampling whole meetings</strong>: the speeches of one
		meeting are drawn together, so the band widens where a year's share rests on a few debates.
		Resampling alone cannot show uncertainty about a period in which no meeting used the word, which
		is why the Wilson interval is kept as its floor. The other intervals, in
		<em>Who says it, and in what debate</em> on the Chronology, <em>Speakers by rate</em> on Actors,
		<em>What the word is doing</em> under Words in context, the month-of-year calendar and the
		institutional breakdowns, are <strong>meeting-adjusted 95% Wilson intervals</strong>. They are
		widened to allow for repeated speeches inside the same meeting, so clustered debates do not make
		an interval look narrower than it is. Wider intervals usually accompany smaller totals or heavy
		concentration within a few meetings.
	</p>
	<p>
		Neither kind accounts for classification errors or missing records. The observed corpus share
		itself is a count of available records, and comparing overlapping intervals is not a formal
		significance test.
	</p>

	<h2 id="lexical-measures">Understanding the vocabulary tables</h2>
	<p>
		A <strong>word window</strong> contains a specified number of words before and after a term. A
		<strong>collocate</strong>
		is a word counted in those windows. Overlapping windows are merged to avoid counting the same surrounding
		text twice. Common function words are removed; word forms such as <em>crime</em> and
		<em>crimes</em> remain separate.
	</p>
	<dl>
		<dt>Log ratio</dt>
		<dd>
			Compares a word's frequency per word of text in two sets. +1 means twice the comparison
			frequency, +2 four times and +3 eight times. Zero means equal rates; negative values mean a
			lower rate. A small adjustment permits calculation when a count is zero.
		</dd>
		<dt>Conservative log ratio</dt>
		<dd>
			The smallest log ratio the counts still support once the thousands of words tested are allowed
			for: the end nearest zero of an exact 95% interval, shared among every word tested. Zero when
			the counts are consistent with equal rates. Keyword tables are ranked by it, so a word used
			only a handful of times cannot rank, however exclusive it is.
		</dd>
		<dt>G² (log-likelihood)</dt>
		<dd>
			Tests departure from equal word frequencies in the two sets. Larger values can reflect a
			larger difference, more text or both. The published tables apply a minimum G² before ranking
			words. G² is neither a confidence percentage nor a measure of historical importance.
		</dd>
		<dt>logDice</dt>
		<dd>
			Ranks the association between a term and a nearby word using their joint count relative to
			their individual counts. Higher scores mean a stronger association. It is a different measure
			from log ratio; row order and dot position can therefore differ.
		</dd>
		<dt>Spread (DP)</dt>
		<dd>
			Measures how unevenly a word is distributed across speeches, allowing for speech length.
			Values near zero mean relatively even distribution; values near one mean concentration in a
			small part of the text. Speech and meeting counts help identify results dominated by a few
			debates.
		</dd>
		<dt>nPMI</dt>
		<dd>
			Measures whether two terms occur in the same speech more often than expected from their
			individual frequencies. Zero corresponds to independence; positive values indicate
			association, up to 1. A high score does not require the terms to occur next to each other.
			Rare pairs still need careful interpretation.
		</dd>
	</dl>

	<h3 id="keyness">Choosing comparison speeches</h3>
	<p>
		For the genocide vocabulary comparison, speeches using the term are paired with speeches without
		it that share their {matchedOn(data.keyness.matched_on)}. {count(data.keyness.target_speeches)} of
		{count(data.keyness.eligible_target_speeches)} eligible speeches found a partner ({percent(
			data.keyness.coverage
		)}), giving {count(data.keyness.control_speeches)} comparison speeches. The {data.keyness
			.short_strata.length} groups with insufficient partners remain short.
	</p>
	<p>
		Matching reduces differences in the recorded context but cannot hold every aspect of a debate
		constant. The whole-corpus comparison shows how results change without matching. Random matching
		is repeated {data.keyness.stability.repetitions} times to assess sensitivity to the choice of partners.
		The Actors page applies a separate matched comparison to each delegation's vocabulary across its speeches.
	</p>

	<h3 id="sentences">Passages and sentence boundaries</h3>
	<p>
		The concordance gives each match with surrounding text and a full sentence. Rules account for
		abbreviations such as <code>Mr.</code> and document symbols such as <code>S/PV.3453</code>.
		Across {count(lines)} concordance entries, {count(longSentences)} ({percent(
			longSentences / lines
		)}) have sentences longer than 500 characters. These may be long sentences or missed boundaries
		caused by scanning or sentence-splitting errors. Check the full speech before quoting.
	</p>

	<h2 id="embeddings">Semantic embeddings and the speech map</h2>
	<p>
		A language model converts each speech into a list of numbers, its <strong>embedding</strong>.
		The numbers represent patterns of wording and meaning learned by the model. Comparing these
		lists can retrieve speeches about similar subjects even when their wording differs. Long
		speeches are divided into overlapping sections; their embeddings are combined using weights
		based on section length.
	</p>
	<p>
		<strong>Cosine similarity</strong> compares the direction of two embeddings. Scores closer to 1 indicate
		more similar representations; the score is not a percentage of agreement or shared meaning. The related-speech
		list uses approximate search over the original embeddings and can miss some of the closest speeches.
	</p>
	<p>
		<strong>UMAP</strong> places the embeddings on a flat map while trying to preserve local neighbours.
		Compressing many numerical dimensions into two changes distances. The axes have no direct meaning,
		and large gaps or apparent clusters do not establish political blocs. Map filters hide speeches without
		recalculating their positions.
	</p>
	<p>
		The map reports how many neighbours are lost in a diagnostic sample and how often approximate
		search recovers the ten closest speeches found by exact search. Publication requires at least
		80% recovery in the search check. These checks evaluate computation and distortion; interpreting
		similarity still requires reading the texts. The <a href={resolve('/semantic')}>Semantic map</a> reports
		whether the data are available.
	</p>

	<h2 id="model-labels">Model classifications and human review</h2>
	<p>
		The <a href={resolve('/usage')}>Usage page</a> asks a language model to classify individual
		mentions. A <strong>referent</strong> is the event, situation or general concept a mention
		concerns. <strong>Speaker position</strong> records whether the passage asserts, rejects, conditionally
		applies or reports a genocide claim, among other categories. These labels describe the model's interpretation
		of a passage; they do not establish whether an event was genocide.
	</p>
	<p>
		Several models read the same mentions with the same instructions, and the page shows one at a
		time. The one it opens on is a default, not a reference: no model's labels have been checked
		against human coding yet. A switch changes the model for every figure and download, and the
		address records which one was shown.
	</p>
	<p>
		A valid model response must use the permitted categories and quote text found in the speech.
		Those checks cannot show that the interpretation is correct. The human reference sample is coded
		independently by two readers; unresolved disagreements and later adjudications are kept
		explicit. The Usage page reports coverage and review progress for every model.
	</p>
	<p>
		<strong>Observed agreement</strong> is the proportion of identical labels.
		<strong>Kappa</strong>
		adjusts for agreement expected from each reader's label frequencies; <strong>PABAK</strong> here uses
		an alternative equal-category chance baseline. They can differ sharply when one label dominates. Agreement
		between models measures consistency, not accuracy.
	</p>
	<p>
		<strong>Precision</strong> asks how many model assignments to a category match the human
		reference; <strong>recall</strong> asks how many reference examples the model finds.
		<strong>F1</strong> combines the two, with 1 indicating a perfect match. Weighted F1 gives frequent
		categories more weight; macro F1 averages the eligible categories equally. Read these scores with
		sample sizes, exclusions and abstentions.
	</p>

	<h2>Analysis steps and checks</h2>
	<p>
		The following scripts produce the displayed analyses or related optional outputs. <strong>
			Automatic checks
		</strong> cover data consistency and implementation; they do not mean a researcher has verified every
		passage. Model-based results require separate interpretation and validation.
	</p>
	<ScrollRegion label="Analysis steps">
		<table class="ledger">
			<thead>
				<tr><th>Step</th><th>Purpose and checks</th><th>Output</th><th>Status</th></tr>
			</thead><tbody>
				{#each steps as step (step.id)}<tr>
						<td class="step"><code>{step.id}</code></td><td>
							{step.does}<span class="checks">{step.checks}</span>
						</td><td><code class="artefact">{step.artefact}</code></td><td
							class="state"
							data-state={step.state}
						>
							{step.says}
						</td>
					</tr>{/each}
			</tbody>
		</table>
	</ScrollRegion>

	<h2>Reproducing and citing the analysis</h2>
	<p>
		The <a href={REPO}>repository</a> contains scripts, configuration, tests and instructions.
		Analytical files record their inputs and settings. An <code>analysis_hash</code> is a content identifier:
		it changes with the analytical data or declared settings, but not solely with the generation time.
		Retain that identifier and the filters when saving or citing a result.
	</p>
	<p>
		The source corpus is released under CC0. The code uses the <a href="{REPO}/blob/main/LICENSE">
			MIT licence
		</a>; project-generated tables and figures use
		<a href="{REPO}/blob/main/LICENSE-DATA.md">CC BY 4.0</a>. Cite the project using
		<a href="{REPO}/blob/main/CITATION.cff">CITATION.cff</a> and cite the source corpus as well.
	</p>
	<p>
		The steps that need GPUs — embeddings, the topic comparison, lemmatisation and the model
		classifications — ran on <em>festus</em>, the university cluster. Calculations were performed
		using the festus-cluster of the Bayreuth Centre for High Performance Computing (<a
			href="https://www.bzhpc.uni-bayreuth.de"
		>
			https://www.bzhpc.uni-bayreuth.de
		</a>), funded by the Deutsche Forschungsgemeinschaft (DFG, German Research Foundation) -
		523317330.
	</p>
	<h3 id="machine-readable">Machine-readable data and MCP</h3>
	<p>
		Every table and verbatim meeting file this dashboard loads is published statically under
		<code>data/</code>. Agents, scripts and custom Model Context Protocol (MCP) servers can discover
		endpoints, schemas, join keys and review status through
		<a href={resolve('/llms.txt')}><code>llms.txt</code></a>,
		<a href={resolve('/data-catalog.json')}><code>data-catalog.json</code></a> and the build
		<a href="{PUBLIC_ORIGIN}/data/manifest.json"><code>data/manifest.json</code></a>. A starter
		Python MCP server and accompanying <code>SKILL.md</code> live in the repository under
		<a href="{REPO}/blob/main/docs/MCP.md"><code>docs/MCP.md</code></a> and
		<a href="{REPO}/tree/main/examples/mcp-starter"><code>examples/mcp-starter/</code></a>.
	</p>
	<p class="quiet">
		Word-list version {data.series.meta.lexicon_version}. Data generated {data.series.meta
			.generated}.
	</p>
</article>

<style>
	.prose > * {
		max-width: var(--measure);
	}

	.prose > :global(.table-scroll) {
		max-width: 100%;
		margin: var(--sp-4) 0 var(--sp-6);
	}

	.standfirst {
		font-size: var(--step-1);
		line-height: 1.5;
		color: var(--ink-2);
		margin-bottom: var(--sp-6);
	}

	h2 {
		margin-top: var(--sp-7);
	}

	h3 {
		margin-top: var(--sp-5);
	}

	/* The section headings in a column of their own, where they can be skimmed,
	   and the text beside them at the prose measure. The ledger takes the whole
	   width, because a table is not prose. */
	@media (min-width: 64rem) {
		.prose {
			display: grid;
			grid-template-columns: minmax(0, 4fr) minmax(0, 8fr);
			column-gap: var(--sp-7);
			align-items: start;
		}

		.prose > * {
			grid-column: 2;
		}

		.prose > h1,
		.prose > .standfirst,
		.prose > :global(.table-scroll) {
			grid-column: 1 / -1;
		}

		.prose > h2 {
			grid-column: 1;
		}

		.prose > h2 + * {
			margin-top: var(--sp-7);
		}

		dl {
			display: grid;
			grid-template-columns: 10rem minmax(0, 1fr);
			gap: var(--sp-3) var(--sp-5);
			margin-top: 0;
		}

		dd {
			margin: 0;
		}
	}

	dt {
		font-weight: 600;
	}

	/* A ledger, not prose: what each step establishes, the artefact it leaves,
	   and the state a reader should hold that artefact to. */
	.ledger {
		min-width: 46rem;
	}

	.ledger td {
		vertical-align: baseline;
		padding-right: var(--sp-4);
	}

	.step code,
	.artefact {
		white-space: nowrap;
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	.checks {
		display: block;
		margin-top: var(--sp-1);
		font-family: var(--sans);
		font-size: var(--step--2);
		line-height: 1.5;
		color: var(--ink-3);
	}

	/* Register colours are data, and the state of an artefact is a datum. */
	.state {
		font-family: var(--sans);
		font-weight: 600;
		font-size: var(--step--1);
		white-space: nowrap;
	}

	/* Automatic checks are a computed fact, so they take the computed state
	   colour rather than a register hue (DESIGN.md's Quarantine Rule): 5.5:1 on
	   the zebra row, where the preventive register was 4.36:1. */
	.state[data-state='verified'] {
		color: var(--state-ok);
	}

	.state[data-state='open'] {
		color: var(--state-bad);
	}

	.ocr-table {
		min-width: 36rem;
	}

	.ocr-table tbody th {
		text-align: left;
		font-weight: 500;
		font-variant-numeric: tabular-nums;
	}

	.state[data-state='unadopted'] {
		color: var(--ink-3);
	}

	/* The one state that is not a register colour, because it is not a claim
	   about the analysis: it is a warning about who made the labels. */
	.state[data-state='experimental'] {
		color: var(--state-warn);
	}

	p.quiet {
		color: var(--ink-3);
	}

	/* The one thing on this page that is genuinely open, marked as such. */
</style>
