const rollBtn = document.getElementById("roll-btn");
const resetBtn = document.getElementById("reset-btn");
const playerStats = document.getElementById("player-stats");
const gameLog = document.getElementById("game-log");
const boardContainer = document.getElementById("board-container");

var gameState = null;
var i18n = {};

const LANG_KEY = "erlobiznes-lang";
const RULES_SEEN_KEY = "erlobiznes-rules-seen";
const SUPPORTED_LANGS = ["pl", "en", "es", "de", "zh"];
const LANG_ALIASES = {
	polish: "pl",
	"pl-pl": "pl",
	pl: "pl",
	english: "en",
	"en-us": "en",
	"en-gb": "en",
	en: "en",
	espanol: "es",
	español: "es",
	spanish: "es",
	"es-es": "es",
	castellano: "es",
	esp: "es",
	es: "es",
	deutsch: "de",
	german: "de",
	ger: "de",
	deu: "de",
	"de-de": "de",
	"deu-de": "de",
	de: "de",
	mandarin: "zh",
	chinese: "zh",
	"zh-cn": "zh",
	"zh-tw": "zh",
	cmn: "zh",
	"zh-hans": "zh",
	zh: "zh",
};

function storageGet(key) {
	try {
		return localStorage.getItem(key);
	} catch {
		return null;
	}
}
function storageSet(key, value) {
	try {
		localStorage.setItem(key, value);
	} catch {
		/* private mode */
	}
}
function normalizeLang(value) {
	if (!value) return "pl";
	const code = String(value).trim().toLowerCase();
	if (LANG_ALIASES[code]) return LANG_ALIASES[code];
	const primary = code.split("-")[0].split("_")[0].split(",")[0].trim();
	return SUPPORTED_LANGS.includes(primary) ? primary : LANG_ALIASES[primary] || "pl";
}
// Default stays Polish (existing behavior); only a saved choice overrides.
let currentLang = normalizeLang(storageGet(LANG_KEY));
let boardLang = null;
let languageSeq = 0;

// Polish fallback if a language file fails to load (dynamic keys only).
const FALLBACK_I18N = {
	game_reset: "Gra została zresetowana.",
	game_over: "Koniec gry! Zresetuj, aby zagrać ponownie.",
	game_over_winner: "Koniec gry! Zwycięzca: {name}",
	brak: "brak",
	in_jail: "(W więzieniu)",
	network_error: "Błąd połączenia.",
	net_worth: "Majątek: {value} $",
	bankrupt_suffix: "(bankrut)",
	mortgage_btn: "Zastaw",
	no_mortgageable: "Brak nieruchomości do zastawienia.",
	build_house: "Buduj dom",
	build_hotel: "Buduj hotel",
	sell_building: "Sprzedaj budynek",
	auction_error: "Błąd licytacji",
	trade_error: "Błąd handlu",
	mortgage_confirm: "Zastawić {name}?",
	unmortgage_confirm: "Wykupić zastaw {name}?",
	rent_claim_text: "{owner} może pobrać {amount}$ czynszu od {payer} ({field})",
	payment_rent_text: "{name} — czynsz {amount}$",
	payment_tax_text: "{name} — podatek {amount}$",
	payment_card_text: "{name} — karta Szansy {amount}$",
};

function t(key, params) {
	// Dot paths (e.g. "trade.invalid_data") walk nested objects in i18n.
	const nested = key.split(".").reduce((obj, part) => obj?.[part], i18n);
	let tpl = nested ?? i18n?.titles?.[key] ?? FALLBACK_I18N[key] ?? key;
	if (params) for (const [k, v] of Object.entries(params)) tpl = tpl.replaceAll(`{${k}}`, v);
	return tpl;
}
function displayName(obj) {
	return obj?.display_name ?? obj?.name ?? "";
}
function localizedFieldName(canonical) {
	const field = gameState?.board?.find((f) => f.name === canonical);
	return field ? displayName(field) : canonical;
}
async function langFetch(url, opts = {}) {
	const headers = { ...(opts.headers || {}), "X-Erlo-Lang": currentLang };
	return fetch(url, { ...opts, headers });
}

const diceContainer = document.getElementById("dice-container");
const diceVisual = document.getElementById("dice-visual");
const diceTotal = document.getElementById("dice-total");

// Trade elements
const tradeBtn = document.getElementById("trade-btn");
const tradeInitModal = document.getElementById("trade-init-modal");
const tradeTargetSelect = document.getElementById("trade-target-select");
const tradeActionSelect = document.getElementById("trade-action-select");
const tradePropertySelect = document.getElementById("trade-property-select");
const tradePriceInput = document.getElementById("trade-price-input");
const tradeInitSendBtn = document.getElementById("trade-init-send");
const tradeInitCancelBtn = document.getElementById("trade-init-cancel");

const tradeRespondModal = document.getElementById("trade-respond-modal");
const tradeRespondText = document.getElementById("trade-respond-text");
const tradeCounterSection = document.getElementById("trade-counter-section");
const tradeCounterPrice = document.getElementById("trade-counter-price");
const tradeBtnAccept = document.getElementById("trade-btn-accept");
const tradeBtnReject = document.getElementById("trade-btn-reject");
const tradeBtnCounter = document.getElementById("trade-btn-counter");
const tradeBtnSendCounter = document.getElementById("trade-btn-send-counter");

// Purchase decision elements
const buyModal = document.getElementById("buy-modal");
const buyModalText = document.getElementById("buy-modal-text");
const buyAcceptBtn = document.getElementById("buy-accept");
const buyDeclineBtn = document.getElementById("buy-decline");
const buyMortgageSection = document.getElementById("buy-mortgage-section");
const buyMortgageList = document.getElementById("buy-mortgage-list");
const buyAuctionBtn = document.getElementById("buy-auction-btn");
const buyTryBtn = document.getElementById("buy-try-btn");

// Payment (rent/tax) elements
const paymentModal = document.getElementById("payment-modal");
const paymentModalText = document.getElementById("payment-modal-text");
const paymentMortgageList = document.getElementById("payment-mortgage-list");
const paymentBuildingsSection = document.getElementById("payment-buildings-section");
const paymentBuildingsList = document.getElementById("payment-buildings-list");
const paymentResolveBtn = document.getElementById("payment-resolve-btn");

// Rent claim elements
const rentClaimModal = document.getElementById("rent-claim-modal");
const rentClaimText = document.getElementById("rent-claim-text");
const rentClaimBtn = document.getElementById("rent-claim-btn");
const rentForgoBtn = document.getElementById("rent-forgo-btn");

// Build elements
const buildPanel = document.getElementById("build-panel");
const buildList = document.getElementById("build-list");
const endTimedBtn = document.getElementById("end-timed-btn");

// Game over elements
const gameOverModal = document.getElementById("game-over-modal");
const gameOverText = document.getElementById("game-over-text");
const gameOverResetBtn = document.getElementById("game-over-reset");

// Info popup elements (chance cards, jail notices)
const infoModal = document.getElementById("info-modal");
const infoModalKicker = document.getElementById("info-modal-kicker");
const infoModalTitle = document.getElementById("info-modal-title");
const infoModalText = document.getElementById("info-modal-text");
const infoOkBtn = document.getElementById("info-ok-btn");

// Auction elements
const auctionModal = document.getElementById("auction-modal");
const auctionText = document.getElementById("auction-text");
const auctionCurrentBid = document.getElementById("auction-current-bid");
const auctionBidSection = document.getElementById("auction-bid-section");
const auctionBidInput = document.getElementById("auction-bid-input");
const auctionBidBtn = document.getElementById("auction-bid-btn");
const auctionPassBtn = document.getElementById("auction-pass-btn");

// Final cube orientation [rotateX, rotateY] that brings each value to the
// front. Faces are placed opposites-sum-to-7: 1 front, 6 back, 3 right,
// 4 left, 2 top, 5 bottom (see .face-N transforms in style.css).
const FACE_ORIENTATION = {
	1: [0, 0],
	2: [-90, 0],
	3: [0, -90],
	4: [0, 90],
	5: [90, 0],
	6: [0, 180],
};

function prefersReducedMotion() {
	return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

// Builds one 3D cube per die and returns how long the tumble runs (ms), so
// rollDice can pop the total and move the pawn only after dice settle.
function renderDiceVisual(rolls) {
	diceVisual.innerHTML = "";
	const reduced = prefersReducedMotion();
	let dieIndex = 0;
	let rollMs = 0;

	for (const pair of rolls) {
		for (const val of pair) {
			const [faceX, faceY] = FACE_ORIENTATION[val] ?? [0, 0];
			// Extra whole turns on top of the final orientation: the cube
			// spins through faces and decelerates onto the rolled value.
			const turnsX = 360 * (2 + Math.floor(Math.random() * 2)) * (Math.random() < 0.5 ? -1 : 1);
			const turnsY = 360 * (2 + Math.floor(Math.random() * 2)) * (Math.random() < 0.5 ? -1 : 1);
			const duration = reduced ? 0 : 1000 + dieIndex * 130 + Math.random() * 120;
			const delay = reduced ? 0 : dieIndex * 60;

			const rollWrap = document.createElement("div");
			rollWrap.className = "die-roll";
			rollWrap.style.setProperty("--to-x", `${faceX + turnsX}deg`);
			rollWrap.style.setProperty("--to-y", `${faceY + turnsY}deg`);
			rollWrap.style.setProperty("--face-x", `${faceX}deg`);
			rollWrap.style.setProperty("--face-y", `${faceY}deg`);
			rollWrap.style.setProperty("--roll-dur", `${duration}ms`);
			rollWrap.style.setProperty("--roll-delay", `${delay}ms`);
			rollWrap.style.setProperty("--land-x", `${dieIndex % 2 ? 8 : -6}px`);

			const die = document.createElement("div");
			die.className = `die die-${val}`;
			const cube = document.createElement("div");
			cube.className = "die-cube";
			for (let face = 1; face <= 6; face++) {
				const faceEl = document.createElement("div");
				faceEl.className = `face face-${face}`;
				for (let i = 1; i <= 7; i++) {
					const dot = document.createElement("div");
					dot.className = `dot dot-${i}`;
					faceEl.appendChild(dot);
				}
				cube.appendChild(faceEl);
			}
			die.appendChild(cube);

			const shadow = document.createElement("div");
			shadow.className = "die-shadow";
			rollWrap.append(die, shadow);
			diceVisual.appendChild(rollWrap);

			rollMs = Math.max(rollMs, duration + delay);
			dieIndex++;
		}
	}
	return rollMs;
}

async function fetchState(seq) {
	const res = await langFetch("/state");
	const state = await res.json();
	if (seq !== undefined && seq !== languageSeq) return;
	gameState = state;
	render();
}

async function rollDice() {
	if (rollBtn.disabled) return;
	rollBtn.disabled = true;
	try {
		const res = await langFetch("/roll", { method: "POST" });
		const data = await res.json();

		const moverIdx = data.rolled_by;
		for (const move of data.moves || []) {
			// Show the container before rendering so the tumble animation
			// starts on insertion, not while display:none.
			diceContainer.style.display = "block";
			diceTotal.classList.remove("pop"); // total hidden while dice fly
			diceTotal.textContent = move.roll.total;
			const rollMs = renderDiceVisual(move.roll.rolls);
			// Total pops and the pawn moves only once the dice have settled
			await new Promise((r) => setTimeout(r, rollMs));
			diceTotal.classList.add("pop");
			await new Promise((r) => setTimeout(r, prefersReducedMotion() ? 0 : 180));
			await animateMovement(moverIdx, move.start, move.end);
		}

		if (data.messages) {
			for (const msg of data.messages) {
				if (["czynsz", "rent", "alquiler", "Miete", "租金"].some((w) => msg.includes(w))) {
					addLog(`💰 ${msg}`); // Fancy icons for payments
				} else {
					addLog(msg);
				}
			}
		}

		// state.current_player_idx from server is authoritative
		gameState = data.state;

		if (gameState.game_over) {
			addLog(t("game_over"));
		}

		render();
		for (const popup of data.popups || []) {
			rollBtn.disabled = true;
			await showInfoPopup({
				kicker: popup.kind === "chance" ? t("Szansa") : t("Info"),
				title: popup.title,
				message: popup.message,
			});
		}
	} catch (e) {
		addLog(t("network_error"));
	} finally {
		// Keep the button dead when the game ended, a trade blocks turns,
		// a buy decision is pending, a payment is pending, or an auction is in progress
		rollBtn.disabled =
			!!gameState?.game_over ||
			!!gameState?.active_trade ||
			!!gameState?.pending_purchase ||
			!!gameState?.pending_payment ||
			!!gameState?.pending_rent_claim ||
			!!gameState?.active_auction;
	}
}

// One pawn step, ms. Shared by animateMovement pacing and the FLIP slide
// transition in updateMarkers so the pawn arrives exactly as the next hop starts.
const PAWN_STEP_MS = 160;

// Pawn design size in CSS px; updateMarkers scales it down to fit short fields.
const PAWN_BASE_W = 28;
const PAWN_BASE_H = 33;
const PAWN_SCALE_MIN = 0.45;
const PAWN_SCALE_MAX = 1.35;

function pawnScaleFor(fieldEl) {
	const h = fieldEl?.offsetHeight || fieldEl?.clientHeight || 0;
	if (!h) return 1; // jsdom/off-screen: keep natural size
	const raw = (h * 0.42) / PAWN_BASE_H;
	return Math.round(Math.max(PAWN_SCALE_MIN, Math.min(PAWN_SCALE_MAX, raw)) * 1000) / 1000;
}

async function animateMovement(pIdx, start, end) {
	const boardSize = gameState.board.length;
	const reduced = prefersReducedMotion();
	const stepMs = reduced ? 30 : PAWN_STEP_MS;
	let current = start;
	let prevFieldEl = document.getElementById(`field-${current}`);

	// Drop a previous landing settle before walking again (doubles animate two
	// moves back to back): keeping it would suppress the hop keyframes.
	const startMarker = document.querySelector(`.player-marker[data-player="${pIdx}"]`);
	if (startMarker) {
		clearTimeout(startMarker._landedTimer);
		startMarker._landedTimer = null;
		startMarker.classList.remove("just-landed");
	}

	// Simple path finding (always forward)
	while (current !== end) {
		current = (current + 1) % boardSize;

		// Temporarily update position for the marker; flipIdx slides the
		// persistent pawn node from the previous field to this one.
		gameState.players[pIdx].position = current;
		updateMarkers(pIdx, pIdx);

		const fieldEl = document.getElementById(`field-${current}`);
		const marker = document.querySelector(`.player-marker[data-player="${pIdx}"]`);
		if (marker && !reduced) {
			// Lean the hop toward the next field, from field-centre delta.
			if (prevFieldEl && fieldEl) {
				const a = prevFieldEl.getBoundingClientRect();
				const b = fieldEl.getBoundingClientRect();
				const dx = b.left + b.width / 2 - (a.left + a.width / 2);
				const dy = b.top + b.height / 2 - (a.top + a.height / 2);
				const len = Math.hypot(dx, dy);
				marker.style.setProperty("--lean-x", len ? (dx / len).toFixed(2) : "0");
			}
			// Restart the hop keyframe on every step (reflow between toggles).
			marker.classList.remove("hopping");
			void marker.offsetWidth;
			marker.classList.add("hopping");
		}
		if (fieldEl) {
			fieldEl.classList.add("landed");
			setTimeout(() => fieldEl.classList.remove("landed"), 300);
		}
		prevFieldEl = fieldEl;
		await new Promise((r) => setTimeout(r, stepMs));
	}

	const marker = document.querySelector(`.player-marker[data-player="${pIdx}"]`);
	if (marker) {
		marker.classList.remove("moving", "hopping");
		if (!reduced && current !== start) {
			// Toggle so the settle animation restarts even if the class was
			// already present from a previous move.
			marker.classList.remove("just-landed");
			void marker.offsetWidth;
			marker.classList.add("just-landed");
			clearTimeout(marker._landedTimer);
			marker._landedTimer = setTimeout(() => {
				marker.classList.remove("just-landed");
				marker._landedTimer = null;
			}, 320);
		}
	}
}

async function resetGame() {
	const res = await langFetch("/reset", { method: "POST" });
	const data = await res.json();
	gameState = data.state;
	diceContainer.style.display = "none";
	gameLog.innerHTML = "";
	addLog(t("game_reset"));
	render();
}

function addLog(msg) {
	const div = document.createElement("div");
	div.className = "log-entry";
	div.textContent = msg;
	gameLog.prepend(div);
}

function render() {
	if (!gameState) return;

	// Render stats
	playerStats.innerHTML = gameState.players
		.map((p, idx) => {
			const isActive = idx === gameState.current_player_idx;
			const propertiesHtml =
				p.properties.length > 0
					? p.properties
							.map((prop) => {
								const colorClass = prop.country
									? `prop-${prop.country.toLowerCase().replace("ą", "a")}`
									: `prop-${prop.type}`;
								const mortgagedClass = prop.mortgaged ? "mortgaged" : "";
								const mortgagedIcon = prop.mortgaged ? " 🔒" : "";
								const buildingIcon = prop.hotel ? " 🏨" : prop.houses ? ` 🏠${prop.houses}` : "";
								return `<span class="property-chip ${colorClass} ${mortgagedClass}" data-prop-id="${prop.id}">${displayName(prop)}${mortgagedIcon}${buildingIcon}</span>`;
							})
							.join("")
					: `<span style="color: var(--text-muted)">${t("brak")}</span>`;

			return `
        <div class="player-card ${isActive ? "active" : ""}">
            <div class="player-name">
                <span class="player-color-indicator player-${idx}-bg">${idx + 1}</span>
                ${p.name} ${p.in_jail ? t("in_jail") : ""}
                ${isActive ? '<span class="active-dice-icon">🎲</span>' : ""}
            </div>
            <div class="player-money">${p.money} $ ${p.bankrupt ? t("bankrupt_suffix") : ""} ${idx === gameState.banker_idx ? "🏦" : ""}</div>
            <div style="font-size:0.85rem;color:var(--text-muted);">${t("net_worth", { value: p.net_worth ?? "?" })}</div>
            <div style="font-size: 0.9rem; color: var(--text-muted); margin-top: 0.5rem">
                ${i18n.titles?.["Akty Własności:"] || "Properties:"}<br>
                <div style="margin-top: 4px;">${propertiesHtml}</div>
            </div>
        </div>
`;
		})
		.join("");

	// Render board once per language if needed or update markers.
	// Field spans are baked at renderBoard() time, so a language switch
	// (localized display_name in state) must force a rebuild.
	const stateLang = gameState.lang || currentLang;
	if (document.querySelectorAll(".field").length === 0 || boardLang !== stateLang) {
		renderBoard();
		validateBoard();
		boardLang = stateLang;
	}
	updateMarkers();
	updateBuildings();
	fitFieldLabels();
	checkTradeState();
	checkPurchaseState();
	checkPaymentState();
	checkAuctionState();
	checkRentClaimState();
	renderBuildPanel();
	checkGameOverState();
}

function checkRentClaimState() {
	if (!gameState || !rentClaimModal) return;
	if (gameState.pending_rent_claim && !gameState.game_over) {
		const c = gameState.pending_rent_claim;
		const owner = gameState.players[c.owner_idx];
		const payer = gameState.players[c.player_idx];
		// Localize by field_id at render time: c.field_name was rendered in the
		// language active when the claim was created.
		const claimField = gameState.board?.find((f) => f.id === c.field_id);
		rentClaimText.textContent = t("rent_claim_text", {
			owner: owner.name,
			amount: c.amount,
			payer: payer.name,
			field: claimField ? displayName(claimField) : c.field_name,
		});
		rentClaimModal.style.display = "block";
		rollBtn.disabled = true;
	} else {
		rentClaimModal.style.display = "none";
	}
}

async function sendRentClaim(claim) {
	if (!gameState?.pending_rent_claim) return;
	const res = await langFetch("/rent/claim", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			player_idx: gameState.pending_rent_claim.owner_idx,
			claim: claim,
		}),
	});
	const data = await res.json();
	handleBackendResponse(data);
}

rentClaimBtn?.addEventListener("click", () => sendRentClaim(true));
rentForgoBtn?.addEventListener("click", () => sendRentClaim(false));

function bindActionButton(button, action) {
	button.addEventListener("click", async () => {
		if (button.disabled) return;
		button.disabled = true;
		try {
			await action();
		} catch {
			button.disabled = false;
			addLog(t("network_error"));
		}
	});
}

function renderBuildPanel() {
	if (!gameState || !buildPanel) return;
	const playerIdx = gameState.current_player_idx;
	const player = gameState.players[playerIdx];
	if (!player || player.in_jail || gameState.game_over) {
		buildPanel.style.display = "none";
		return;
	}
	const cities = player.properties.filter((p) => p.type === "city");
	// Only show when player owns a full country group and no city in that
	// group is mortgaged (server enforces this too; hide dead controls).
	const buildable = cities.filter((c) => {
		const group = gameState.board.filter((f) => f.country === c.country && f.type === "city");
		const owned = group.map((f) =>
			player.properties.find((p) => p.id === f.id || p.name === f.name),
		);
		return owned.every((prop) => prop && !prop.mortgaged);
	});
	if (buildable.length === 0) {
		buildPanel.style.display = "none";
		return;
	}
	buildPanel.style.display = "block";
	buildList.innerHTML = "";
	const bankHouses = gameState.bank_houses ?? 32;
	const bankHotels = gameState.bank_hotels ?? 12;
	const sameRoundOwner = gameState.build_round_owner_idx === playerIdx;
	const buildsThisRound = sameRoundOwner ? gameState.builds_this_round || 0 : 0;
	const builtProps = new Set(sameRoundOwner ? gameState.built_props_this_round || [] : []);
	for (const prop of buildable) {
		const levels = player.properties
			.filter((other) => other.type === "city" && other.country === prop.country)
			.map((other) => (other.hotel ? 5 : other.houses || 0));
		const level = prop.hotel ? 5 : prop.houses || 0;
		const minLevel = Math.min(...levels);
		const canBuild =
			buildsThisRound < 3 && !builtProps.has(prop.id) && player.money >= (prop.house_cost || 0);
		const canHouse =
			canBuild && !prop.hotel && (prop.houses || 0) < 4 && level === minLevel && bankHouses > 0;
		const canHotel =
			canBuild && !prop.hotel && (prop.houses || 0) >= 4 && level === minLevel && bankHotels > 0;
		const row = document.createElement("div");
		row.style.cssText = "display:flex;gap:4px;align-items:center;margin:3px 0;font-size:0.8rem;";
		const label = prop.hotel ? "🏨" : `🏠${prop.houses || 0}`;
		row.innerHTML = `<span style="flex:1;">${displayName(prop)} ${label} (${prop.house_cost}$)</span>`;
		if (!prop.hotel && (prop.houses || 0) < 4) {
			const b = document.createElement("button");
			b.className = "btn secondary";
			b.textContent = t("build_house");
			b.disabled = !canHouse;
			bindActionButton(b, () => sendBuild(prop.id, "house"));
			row.appendChild(b);
		}
		if (!prop.hotel && (prop.houses || 0) >= 4) {
			const b = document.createElement("button");
			b.className = "btn secondary";
			b.textContent = t("build_hotel");
			b.disabled = !canHotel;
			bindActionButton(b, () => sendBuild(prop.id, "hotel"));
			row.appendChild(b);
		}
		if (prop.hotel || (prop.houses || 0) > 0) {
			const b = document.createElement("button");
			b.className = "btn secondary";
			b.textContent = t("sell_building");
			b.disabled = !canSellPropertyBuilding(player, prop);
			bindActionButton(b, () => sendSellBuilding(prop.id));
			row.appendChild(b);
		}
		buildList.appendChild(row);
	}
}

async function sendBuild(propId, mode) {
	const res = await langFetch("/build", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ player_idx: gameState.current_player_idx, property_id: propId, mode }),
	});
	handleBackendResponse(await res.json());
}

async function sendSellBuilding(propId) {
	const res = await langFetch("/sell-building", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ player_idx: gameState.current_player_idx, property_id: propId }),
	});
	handleBackendResponse(await res.json());
}

endTimedBtn?.addEventListener("click", async () => {
	const res = await langFetch("/game/end", { method: "POST" });
	handleBackendResponse(await res.json());
});

function checkTradeState() {
	if (!gameState) return;

	if (gameState.active_trade) {
		tradeBtn.style.display = "none";
		rollBtn.disabled = true; // Disable rolling while trade active

		const trade = gameState.active_trade;
		const proposerName = gameState.players[trade.proposer_idx].name;
		const targetName = gameState.players[trade.target_idx].name;

		let tradeText = "";
		if (trade.action === "buy") {
			tradeText = i18n.trade?.wants_to_buy
				? i18n.trade.wants_to_buy
						.replace("{proposer}", proposerName)
						.replace("{property}", localizedFieldName(trade.property_name))
						.replace("{price}", trade.price)
						.replace("{target}", targetName)
				: `${proposerName} wants to buy ${trade.property_name} for ${trade.price}$. Deal, ${targetName}?`;
		} else {
			tradeText = i18n.trade?.wants_to_sell
				? i18n.trade.wants_to_sell
						.replace("{proposer}", proposerName)
						.replace("{property}", localizedFieldName(trade.property_name))
						.replace("{price}", trade.price)
						.replace("{target}", targetName)
				: `${proposerName} wants to sell ${trade.property_name} for ${trade.price}$. Deal, ${targetName}?`;
		}

		tradeRespondText.textContent = tradeText;

		tradeCounterSection.style.display = "none";
		tradeBtnAccept.style.display = "block";
		tradeBtnReject.style.display = "block";
		tradeBtnCounter.style.display = "block";
		tradeBtnSendCounter.style.display = "none";
		tradeCounterPrice.value = trade.price;

		tradeRespondModal.style.display = "block";
	} else {
		tradeRespondModal.style.display = "none";
		tradeInitModal.style.display = "none";
		tradeBtn.style.display = "block";
		if (!gameState.game_over) {
			rollBtn.disabled = false;
		}
	}
}

function propertyHasBuildings(prop) {
	return Boolean(prop?.hotel) || (prop?.houses || 0) > 0;
}

function groupHasBuildings(player, prop) {
	if (propertyHasBuildings(prop)) return true;
	if (prop?.type !== "city" || !prop.country) return false;
	return (player.properties || []).some(
		(other) =>
			other.type === "city" && other.country === prop.country && propertyHasBuildings(other),
	);
}

function renderMortgageList(container, playerIdx, onMortgaged) {
	const player = gameState.players[playerIdx];
	container.innerHTML = "";
	for (const prop of player.properties) {
		if (prop.mortgaged || groupHasBuildings(player, prop)) continue;
		const mortgageVal = prop.mortgage_value || 0;
		const row = document.createElement("div");
		row.style.cssText = "display:flex;align-items:center;gap:6px;margin:3px 0;font-size:0.8rem;";
		row.innerHTML = `<span style="flex:1;">${displayName(prop)}</span><span style="color:var(--text-muted);">${mortgageVal}$</span>`;
		const btn = document.createElement("button");
		btn.className = "btn secondary";
		btn.style.cssText = "padding:2px 8px;font-size:0.85rem;";
		btn.textContent = t("mortgage_btn");
		btn.disabled = Boolean(player.in_jail);
		btn.addEventListener("click", async () => {
			btn.disabled = true;
			await onMortgaged(prop.id);
		});
		row.appendChild(btn);
		container.appendChild(row);
	}
	if (container.children.length === 0) {
		container.innerHTML = `<p style="font-size:0.8rem;color:var(--text-muted);">${t("no_mortgageable")}</p>`;
	}
}

function canSellPropertyBuilding(player, prop) {
	if (!propertyHasBuildings(prop) || player.in_jail) return false;
	if (prop.type === "city" && prop.country) {
		const levels = (player.properties || [])
			.filter((other) => other.type === "city" && other.country === prop.country)
			.map((other) => (other.hotel ? 5 : other.houses || 0));
		const level = prop.hotel ? 5 : prop.houses || 0;
		if (level !== Math.max(...levels)) return false;
	}
	return true;
}

function buildingSaleRefund(prop) {
	const refund = Math.floor((prop.house_cost || 0) / 2);
	if (prop.hotel && typeof gameState.bank_houses === "number" && gameState.bank_houses < 4) {
		return refund * 5;
	}
	return refund;
}

function renderPaymentBuildingList(container, playerIdx, onSold) {
	const player = gameState.players[playerIdx];
	container.innerHTML = "";
	const built = (player.properties || []).filter(propertyHasBuildings);
	for (const prop of built) {
		const refund = buildingSaleRefund(prop);
		const row = document.createElement("div");
		row.style.cssText = "display:flex;align-items:center;gap:6px;margin:3px 0;font-size:0.8rem;";
		const label = prop.hotel ? "🏨" : `🏠${prop.houses || 0}`;
		row.innerHTML = `<span style="flex:1;">${displayName(prop)} ${label}</span><span style="color:var(--text-muted);">+${refund}$</span>`;
		const btn = document.createElement("button");
		btn.className = "btn secondary";
		btn.style.cssText = "padding:2px 8px;font-size:0.85rem;";
		btn.textContent = t("sell_building");
		btn.disabled = !canSellPropertyBuilding(player, prop);
		btn.addEventListener("click", async () => {
			btn.disabled = true;
			await onSold(prop.id);
		});
		row.appendChild(btn);
		container.appendChild(row);
	}
	return built.length;
}

function checkPurchaseState() {
	if (!gameState) return;

	if (gameState.pending_purchase && !gameState.game_over) {
		const pp = gameState.pending_purchase;
		const field = gameState.board[pp.field];
		buyModalText.textContent = `${displayName(field)} — ${pp.price}$`;
		if (pp.awaiting_mortgage) {
			buyAcceptBtn.style.display = "none";
			buyDeclineBtn.style.display = "none";
			buyAuctionBtn.style.display = "inline-block";
			buyMortgageSection.style.display = "block";
			const player = gameState.players[gameState.current_player_idx];
			buyTryBtn.style.display = player.money >= pp.price ? "inline-block" : "none";
			renderMortgageList(buyMortgageList, gameState.current_player_idx, async (propId) => {
				await langFetch("/mortgage", {
					method: "POST",
					headers: { "Content-Type": "application/json" },
					body: JSON.stringify({ player_idx: gameState.current_player_idx, property_id: propId }),
				})
					.then((r) => r.json())
					.then((d) => {
						if (d.state) gameState = d.state;
						if (d.messages) for (const m of d.messages) addLog(m);
					});
				await fetchState();
			});
		} else {
			buyAcceptBtn.style.display = "inline-block";
			buyDeclineBtn.style.display = "inline-block";
			buyAuctionBtn.style.display = "none";
			buyMortgageSection.style.display = "none";
			buyTryBtn.style.display = "none";
		}
		buyModal.style.display = "block";
		rollBtn.disabled = true;
	} else {
		buyModal.style.display = "none";
	}
}

function checkPaymentState() {
	if (!gameState || !gameState.pending_payment || gameState.game_over) {
		paymentModal.style.display = "none";
		return;
	}
	const pp = gameState.pending_payment;
	const player = gameState.players[pp.player_idx];
	if (pp.reason === "rent") {
		paymentModalText.textContent = t("payment_rent_text", { name: player.name, amount: pp.amount });
	} else if (pp.reason === "card") {
		paymentModalText.textContent = t("payment_card_text", { name: player.name, amount: pp.amount });
	} else {
		paymentModalText.textContent = t("payment_tax_text", { name: player.name, amount: pp.amount });
	}
	renderMortgageList(paymentMortgageList, pp.player_idx, async (propId) => {
		await langFetch("/mortgage", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ player_idx: pp.player_idx, property_id: propId }),
		})
			.then((r) => r.json())
			.then((d) => {
				if (d.state) gameState = d.state;
				if (d.messages) for (const m of d.messages) addLog(m);
			});
		await fetchState();
	});
	const builtCount = renderPaymentBuildingList(
		paymentBuildingsList,
		pp.player_idx,
		async (propId) => {
			const res = await langFetch("/sell-building", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ player_idx: pp.player_idx, property_id: propId }),
			});
			const d = await res.json();
			if (d.state) gameState = d.state;
			if (d.messages) for (const m of d.messages) addLog(m);
			await fetchState();
		},
	);
	if (paymentBuildingsSection) {
		paymentBuildingsSection.style.display = builtCount > 0 ? "block" : "none";
	}
	paymentResolveBtn.disabled = false;
	paymentModal.style.display = "block";
	rollBtn.disabled = true;
}

function checkAuctionState() {
	if (!gameState) return;

	if (gameState.active_auction && !gameState.game_over) {
		const auction = gameState.active_auction;
		const field = gameState.board[auction.field];
		const isMyTurn = auction.auction_turn === gameState.current_player_idx;
		const canBid = isMyTurn && !gameState.players[auction.auction_turn]?.in_jail;

		auctionText.textContent = `${displayName(field)}`;
		auctionCurrentBid.textContent = auction.current_bid;
		const minBid =
			auction.current_bidder === null ? auction.starting_price : auction.current_bid + 1;
		auctionBidInput.value = minBid;
		auctionBidInput.min = minBid;

		auctionBidSection.style.display = canBid ? "block" : "none";
		auctionBidBtn.style.display = canBid ? "block" : "none";
		auctionPassBtn.style.display = isMyTurn ? "block" : "none";

		auctionModal.style.display = isMyTurn ? "block" : "none";
		rollBtn.disabled = true;
	} else {
		auctionModal.style.display = "none";
	}
}

// Info popup for drawn chance cards and jail notices. Resolves after the
// player dismisses it, so rollDice keeps the roll button disabled meanwhile.
function showInfoPopup({ kicker, title, message }) {
	return new Promise((resolve) => {
		if (!infoModal) {
			resolve();
			return;
		}
		const previousFocus = document.activeElement;
		infoModalKicker.textContent = kicker || "";
		infoModalTitle.textContent = title || "";
		infoModalText.textContent = message || "";
		infoModal.style.display = "block";
		const onKeydown = (e) => {
			if (e.key === "Escape") close();
		};
		const close = () => {
			infoModal.style.display = "none";
			if (infoOkBtn) infoOkBtn.onclick = null;
			infoModal.onclick = null;
			document.removeEventListener("keydown", onKeydown);
			if (previousFocus?.focus) previousFocus.focus();
			resolve();
		};
		if (infoOkBtn) infoOkBtn.onclick = close;
		infoModal.onclick = (e) => {
			if (e.target === infoModal) close();
		};
		document.addEventListener("keydown", onKeydown);
		if (infoOkBtn) infoOkBtn.focus();
	});
}

// Draws little CSS toy houses (or one bigger hotel) in the field cell under
// the label. Rebuilt on every render; cells without buildings are cleared.
function updateBuildings() {
	if (!gameState?.board) return;
	for (const f of document.querySelectorAll(".field")) {
		f.classList.remove("has-buildings");
		f.querySelector(".field-buildings")?.remove();
	}
	for (const p of gameState.players) {
		for (const prop of p.properties || []) {
			const count = prop.hotel ? 1 : Math.min(4, prop.houses || 0);
			if (count <= 0) continue;
			const fieldIdx = gameState.board.findIndex((f) => f.id === prop.id || f.name === prop.name);
			if (fieldIdx === -1) continue;
			const fieldEl = document.getElementById(`field-${fieldIdx}`);
			if (!fieldEl) continue;
			const strip = document.createElement("div");
			strip.className = "field-buildings";
			strip.setAttribute("aria-hidden", "true");
			for (let i = 0; i < count; i++) {
				const house = document.createElement("span");
				house.className = `toy-house${prop.hotel ? " hotel" : ""}`;
				strip.appendChild(house);
			}
			fieldEl.appendChild(strip);
			fieldEl.classList.add("has-buildings");
		}
	}
}

function checkGameOverState() {
	if (!gameState) return;

	if (gameState.game_over) {
		const tpl = t("game_over_winner");
		gameOverText.textContent = tpl.replace("{name}", gameState.winner || "?");
		gameOverModal.style.display = "block";
		// Covers fresh page load on a finished game - rollDice's finally
		// only handles the in-session path
		rollBtn.disabled = true;
	} else {
		gameOverModal.style.display = "none";
	}
}

function validateBoard() {
	const fields = document.querySelectorAll(".field");
	if (fields.length !== 40) {
		console.error(`Board Validation Failed: Expected 40 fields, found ${fields.length}`);
	} else {
		console.log("Board Validation Passed: 40 fields correctly rendered.");
	}
}

function renderBoard() {
	if (!gameState) return;
	const decoration = boardContainer.querySelector(".board-center-decoration");
	boardContainer.innerHTML = "";
	if (decoration) boardContainer.appendChild(decoration);
	const fields = gameState.board;

	const grid = Array(121).fill(null);

	// Bottom row (Right to Left)
	for (let i = 0; i <= 10; i++) grid[120 - i] = i;
	// Left column (Bottom to Top)
	for (let i = 1; i <= 9; i++) grid[110 - i * 11] = 10 + i;
	// Top row (Left to Right)
	for (let i = 0; i <= 10; i++) grid[i] = 20 + i;
	// Right column (Top to Bottom)
	for (let i = 1; i <= 9; i++) grid[10 + i * 11] = 30 + i;

	for (let i = 0; i < 121; i++) {
		const div = document.createElement("div");
		const fieldIdx = grid[i];

		// Explicit positioning to prevent "AI slop" / auto-layout issues
		const row = Math.floor(i / 11) + 1;
		const col = (i % 11) + 1;
		div.style.gridRow = row;
		div.style.gridColumn = col;

		if (fieldIdx !== null && fieldIdx < fields.length) {
			const f = fields[fieldIdx];
			let countryClass = "";
			if (f.type === "city") {
				countryClass = f.country ? f.country.toLowerCase().replace("ą", "a") : "";
			}

			const label = displayName(f);
			div.className = `field ${f.type} ${countryClass}`;
			div.innerHTML = `<span>${label}</span>`;
			div.title = label;
			div.querySelector("span").title = label;
			div.id = `field-${fieldIdx}`;
		} else {
			div.className = "field-empty";
			div.style.visibility = "hidden";
		}
		boardContainer.appendChild(div);
	}
}

// Builds one pawn piece: ground shadow + head/body/base silhouette with the
// player number on the body, so identity reads by shape and number, not color alone.
function createPawn(idx, p) {
	const marker = document.createElement("div");
	marker.dataset.player = idx;
	marker.setAttribute("role", "img");
	marker.setAttribute("aria-label", p?.name ? `${p.name} (${idx + 1})` : "");

	const shadow = document.createElement("span");
	shadow.className = "pawn-shadow";
	const pawn = document.createElement("span");
	pawn.className = "pawn";
	for (const part of ["pawn-head", "pawn-body", "pawn-base"]) {
		const el = document.createElement("span");
		el.className = part;
		pawn.appendChild(el);
	}
	const number = document.createElement("span");
	number.className = "pawn-number";
	number.textContent = idx + 1;
	pawn.appendChild(number);
	marker.append(shadow, pawn);
	return marker;
}

function updateMarkers(movingIdx = -1, flipIdx = -1) {
	for (const f of document.querySelectorAll(".field")) {
		f.classList.remove("owned-p0", "owned-p1");
		f.style.removeProperty("--pawn-reserve");
		// Short cells get a tighter label so the scaled pawn still fits below it.
		f.classList.toggle("compact", f.offsetHeight > 0 && f.offsetHeight < 44);
	}

	// Pawn nodes are persistent per player (reused, moved between fields);
	// recreating them per render would kill transitions and restart animations.
	const existing = new Map(
		[...document.querySelectorAll(".player-marker")].map((m) => [Number(m.dataset.player), m]),
	);
	for (const [idx, m] of existing) {
		if (idx >= gameState.players.length) m.remove();
	}

	// Slot order for players sharing one field, so pawns sit side by side.
	const occupants = new Map();
	for (const p of gameState.players)
		occupants.set(p.position, (occupants.get(p.position) || 0) + 1);
	const slots = new Map();

	for (const [idx, p] of gameState.players.entries()) {
		const fieldEl = document.getElementById(`field-${p.position}`);
		if (fieldEl) {
			const isActive = idx === gameState.current_player_idx;
			let marker = existing.get(idx);
			const fresh = !marker;
			if (fresh) marker = createPawn(idx, p);
			else if (p?.name) marker.setAttribute("aria-label", `${p.name} (${idx + 1})`);

			// Pawn shrinks on short fields so it never overflows the cell or
			// swamps the label (fields drop to ~35px on narrow/tablet windows).
			const scale = pawnScaleFor(fieldEl);
			const pawnWidth = PAWN_BASE_W * scale;

			const total = occupants.get(p.position) || 1;
			const slot = slots.get(p.position) || 0;
			slots.set(p.position, slot + 1);
			// Shared field: space pawns by their own width when the cell allows,
			// otherwise fit them all inside the cell so they don't overlap.
			let slotX = 0;
			if (total > 1) {
				// Unlaid-out (jsdom) field: fall back to full pawn-width spacing.
				const fieldW = fieldEl.clientWidth;
				const room = fieldW > 0 ? Math.max(0, fieldW - 4 - pawnWidth) : pawnWidth * (total - 1);
				const spacing = Math.min(pawnWidth, room / (total - 1));
				slotX = (slot - (total - 1) / 2) * spacing;
			}

			// FLIP: measure before the move so the pawn can slide from the old
			// field instead of teleporting. Only for the walking pawn.
			const flip =
				!fresh && idx === flipIdx && !prefersReducedMotion() && marker.parentElement !== fieldEl;
			const oldRect = flip ? marker.getBoundingClientRect() : null;

			// Preserve the one-off landing settle across className rewrites
			// (e.g. the render() right after animateMovement finishes).
			const wasLanded = !fresh && marker.classList.contains("just-landed");
			marker.className =
				`player-marker player-${idx}` +
				`${isActive ? " active-p" : ""}` +
				`${idx === movingIdx ? " moving" : ""}` +
				`${p.in_jail ? " in-jail" : ""}` +
				`${total > 1 ? " shared" : ""}` +
				`${wasLanded ? " just-landed" : ""}` +
				`${scale < 0.62 ? " pawn-small" : ""}` +
				`${fresh ? " spawn" : ""}`;
			marker.style.setProperty("--pawn-scale", `${scale}`);
			marker.style.setProperty("--slot-x", `${slotX}px`);
			// Keep label height above the pawn: pawn height + bottom gap minus
			// the field's 2px bottom padding (label box ends at padding edge).
			fieldEl.style.setProperty(
				"--pawn-reserve",
				`${Math.max(0, (PAWN_BASE_H + 3) * scale - 2).toFixed(1)}px`,
			);
			fieldEl.appendChild(marker);

			if (oldRect) {
				const newRect = marker.getBoundingClientRect();
				const dx = oldRect.left - newRect.left;
				const dy = oldRect.top - newRect.top;
				if (dx || dy) {
					const token = (marker._flipToken || 0) + 1;
					marker._flipToken = token;
					marker.style.transition = "none";
					marker.style.transform = `translate(${dx}px, ${dy}px)`;
					void marker.offsetWidth;
					marker.style.transition = `transform ${PAWN_STEP_MS}ms ease-out`;
					marker.style.transform = "";
					setTimeout(() => {
						if (marker._flipToken === token) {
							marker.style.transition = "";
							marker.style.transform = "";
						}
					}, PAWN_STEP_MS + 50);
				}
			}
			if (fresh) setTimeout(() => marker.classList.remove("spawn"), 280);
		} else {
			// No field for this position (invalid/injected state): drop the
			// marker instead of leaving it in its previous field.
			existing.get(idx)?.remove();
			existing.delete(idx);
		}

		// Apply ownership borders
		for (const prop of p.properties) {
			const fieldIdx = gameState.board.findIndex((f) => f.name === prop.name);
			if (fieldIdx !== -1) {
				const ownedEl = document.getElementById(`field-${fieldIdx}`);
				if (ownedEl) {
					ownedEl.classList.add(`owned-p${idx}`);
				}
			}
		}
	}
}

// Fallback estimate: ~0.72em per uppercase glyph in Outfit 500 plus the
// CSS letter-spacing (0.03em). Used when layout measurement is unavailable
// (jsdom), so unit tests stay deterministic.
const LABEL_GLYPH_EM = 0.72;
const LABEL_LETTER_SPACING_EM = 0.03;

function rootFontSizePx() {
	const raw = Number.parseFloat(getComputedStyle(document.documentElement).fontSize);
	return Number.isFinite(raw) && raw > 0 ? raw : 16;
}

function measureLabelWord(word, fieldStyle, fontSize, probe) {
	if (!probe || !fieldStyle) return 0;
	probe.textContent = word;
	probe.style.fontFamily = fieldStyle.fontFamily;
	probe.style.fontWeight = fieldStyle.fontWeight;
	probe.style.fontSize = `${fontSize}px`;
	probe.style.letterSpacing = `${LABEL_LETTER_SPACING_EM}em`;
	probe.style.textTransform = fieldStyle.textTransform || "uppercase";
	const width = probe.getBoundingClientRect?.().width ?? 0;
	return Number.isFinite(width) && width > 0 ? width : 0;
}

// Field names stay readable without mid-word breaks: cap each label's font so
// its longest word fits the cell width, mirroring CSS clamp() from the root
// font size. If a word still does not fit at the readability floor, CSS clips
// it (full name stays in the title attribute) rather than breaking words.
function fitFieldLabels() {
	const boardW = boardContainer.clientWidth;
	if (!boardW) return; // not laid out (jsdom)
	const rootPx = rootFontSizePx();
	// Mirror CSS clamp(0.6rem, 1.4cqw, 1.4rem) with root-derived bounds.
	const base = Math.min(1.4 * rootPx, Math.max(0.6 * rootPx, boardW * 0.014));
	const probe = document.createElement("span");
	probe.setAttribute("aria-hidden", "true");
	probe.style.cssText =
		"position:absolute;left:-9999px;top:0;visibility:hidden;white-space:nowrap;pointer-events:none;";
	document.body.appendChild(probe);
	try {
		for (const fieldEl of boardContainer.querySelectorAll(".field[id]")) {
			const label = fieldEl.querySelector("span");
			if (!label) continue;
			const name = (label.textContent || "").trim();
			fieldEl.title = name;
			label.title = name;
			if (fieldEl.classList.contains("compact")) {
				fieldEl.style.removeProperty("font-size"); // CSS compact size
				continue;
			}
			const words = name.split(/\s+/).filter(Boolean);
			if (words.length === 0) {
				fieldEl.style.removeProperty("font-size");
				continue;
			}
			const contentW = Math.max(0, fieldEl.clientWidth - 8); // border + padding
			const style = getComputedStyle(fieldEl);
			let widestPx = 0;
			for (const word of words) {
				widestPx = Math.max(widestPx, measureLabelWord(word, style, base, probe));
			}
			let fit;
			if (widestPx > 0) {
				// Probe rendered at base px; width scales linearly with font size.
				fit = (contentW / widestPx) * base;
			} else {
				const longest = Math.max(1, ...words.map((w) => w.length));
				fit = contentW / (longest * (LABEL_GLYPH_EM + LABEL_LETTER_SPACING_EM));
			}
			fieldEl.style.fontSize = `${Math.max(7, Math.min(base, fit)).toFixed(1)}px`;
		}
	} finally {
		probe.remove();
	}
}

// Webfonts change glyph widths; re-fit once Outfit is ready (guard for jsdom).
if (document.fonts?.ready) {
	document.fonts.ready
		.then(() => {
			if (gameState) fitFieldLabels();
		})
		.catch(() => {});
}

window.addEventListener("resize", () => {
	if (!gameState) return;
	updateMarkers();
	fitFieldLabels();
});

rollBtn.addEventListener("click", rollDice);
resetBtn.addEventListener("click", resetGame);
gameOverResetBtn.addEventListener("click", resetGame);

tradeBtn.addEventListener("click", () => {
	tradeTargetSelect.innerHTML = "";
	for (const [idx, p] of gameState.players.entries()) {
		if (idx !== gameState.current_player_idx) {
			tradeTargetSelect.innerHTML += `<option value="${idx}">${p.name}</option>`;
		}
	}

	updateTradeProperties();
	tradeInitModal.style.display = "block";
});

tradeInitCancelBtn.addEventListener("click", () => {
	tradeInitModal.style.display = "none";
});

function updateTradeProperties() {
	const action = tradeActionSelect.value;
	const targetIdx = Number.parseInt(tradeTargetSelect.value);
	if (Number.isNaN(targetIdx)) return;
	const myIdx = gameState.current_player_idx;
	const ownerIdx = action === "buy" ? targetIdx : myIdx;
	const owner = gameState.players[ownerIdx];

	tradePropertySelect.innerHTML = "";
	for (const prop of owner.properties) {
		if (prop.mortgaged || propertyHasBuildings(prop)) continue;
		const propName = prop.name || prop.__name__;
		tradePropertySelect.innerHTML += `<option value="${propName}">${displayName(prop)}</option>`;
	}
}

tradeTargetSelect.addEventListener("change", updateTradeProperties);
tradeActionSelect.addEventListener("change", updateTradeProperties);

tradeInitSendBtn.addEventListener("click", async () => {
	const targetIdx = Number.parseInt(tradeTargetSelect.value);
	const action = tradeActionSelect.value;
	const propName = tradePropertySelect.value;
	const price = Number.parseInt(tradePriceInput.value);

	if (!propName || Number.isNaN(price) || price <= 0) {
		alert(t("trade.invalid_data"));
		return;
	}

	tradeInitModal.style.display = "none";

	const res = await langFetch("/trade/offer", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			proposer_idx: gameState.current_player_idx,
			target_idx: targetIdx,
			property_name: propName,
			price: price,
			action: action,
		}),
	});
	const data = await res.json();
	if (!res.ok) {
		addLog(data.detail || t("trade_error"));
		return;
	}
	handleBackendResponse(data);
});

async function sendTradeResponse(action, newPrice = null) {
	if (!gameState || !gameState.active_trade) return;
	tradeRespondModal.style.display = "none";
	const res = await langFetch("/trade/respond", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			responder_idx: gameState.active_trade.target_idx,
			response: action,
			new_price: newPrice,
		}),
	});
	const data = await res.json();
	handleBackendResponse(data);
	// Explicitly re-check after handling
	checkTradeState();
}

tradeBtnAccept.addEventListener("click", () => sendTradeResponse("accept"));
tradeBtnReject.addEventListener("click", () => sendTradeResponse("reject"));

tradeBtnCounter.addEventListener("click", () => {
	tradeCounterSection.style.display = "block";
	tradeBtnAccept.style.display = "none";
	tradeBtnReject.style.display = "none";
	tradeBtnCounter.style.display = "none";
	tradeBtnSendCounter.style.display = "block";
});

tradeBtnSendCounter.addEventListener("click", () => {
	const newPrice = Number.parseInt(tradeCounterPrice.value);
	if (Number.isNaN(newPrice) || newPrice <= 0) return;
	sendTradeResponse("counter", newPrice);
});

async function sendPurchaseDecision(decision) {
	buyModal.style.display = "none";
	const res = await langFetch("/purchase/decide", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ decision }),
	});
	const data = await res.json();
	handleBackendResponse(data);
}

buyAcceptBtn.addEventListener("click", () => sendPurchaseDecision("buy"));
buyDeclineBtn.addEventListener("click", () => sendPurchaseDecision("decline"));
buyAuctionBtn.addEventListener("click", async () => {
	const res = await langFetch("/purchase/auction", { method: "POST" });
	const data = await res.json();
	handleBackendResponse(data);
});
buyTryBtn.addEventListener("click", async () => {
	const res = await langFetch("/purchase/try", { method: "POST" });
	const data = await res.json();
	handleBackendResponse(data);
});
paymentResolveBtn.addEventListener("click", async () => {
	const res = await langFetch("/payment/resolve", { method: "POST" });
	const data = await res.json();
	handleBackendResponse(data);
});

async function sendAuctionBid() {
	if (!gameState || !gameState.active_auction) return;
	const amount = Number.parseInt(auctionBidInput.value);
	if (Number.isNaN(amount) || amount <= gameState.active_auction.current_bid) return;

	const res = await langFetch("/auction/bid", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			player_idx: gameState.active_auction.auction_turn,
			amount: amount,
		}),
	});
	const data = await res.json();
	if (!res.ok) {
		addLog(data.detail || t("auction_error"));
		return;
	}
	handleBackendResponse(data);
}

async function sendAuctionPass() {
	if (!gameState || !gameState.active_auction) return;

	const res = await langFetch("/auction/pass", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			player_idx: gameState.active_auction.auction_turn,
		}),
	});
	const data = await res.json();
	if (!res.ok) {
		addLog(data.detail || t("auction_error"));
		return;
	}
	handleBackendResponse(data);
}

auctionBidBtn.addEventListener("click", sendAuctionBid);
auctionPassBtn.addEventListener("click", sendAuctionPass);

function handleBackendResponse(data) {
	if (data.messages) {
		for (const msg of data.messages) {
			addLog(msg);
		}
	}

	// state.current_player_idx from server is authoritative
	if (data.state) {
		gameState = data.state;
	}

	render();
}

// Serialize POST /lang: rapid switches queue up, and a request superseded
// while queued is skipped entirely, so the persisted server language can
// never end up stale (out-of-order completion) vs the UI language.
let langPostChain = Promise.resolve();
let langPostSeq = 0;
function postLanguage(code) {
	const mySeq = ++langPostSeq;
	const run = async () => {
		if (mySeq !== langPostSeq) return; // superseded while queued
		try {
			const res = await langFetch("/lang", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ lang: code }),
			});
			await res.json();
		} catch (e) {
			console.warn("Failed to sync language", e);
		}
	};
	langPostChain = langPostChain.then(run, run);
	return langPostChain;
}

async function loadLanguage(lang = currentLang, seq = ++languageSeq) {
	const code = normalizeLang(lang);
	currentLang = code;
	let data = null;
	try {
		const res = await fetch(`/static/lang/${code}.json`);
		data = await res.json();
	} catch (e) {
		console.warn("Failed to load language file", e);
	}
	if (seq !== languageSeq) return false;
	if (data) i18n = data;
	document.documentElement.lang = code === "zh" ? "zh-CN" : code;
	if (i18n.page_title) document.title = i18n.page_title;
	const langSelectEl = document.getElementById("lang-select");
	if (langSelectEl) langSelectEl.value = code;
	translateDOM();
	renderRules();
	return true;
}

async function setLanguage(lang) {
	const code = normalizeLang(lang);
	const seq = ++languageSeq;
	currentLang = code;
	storageSet(LANG_KEY, currentLang);
	await postLanguage(code);
	if (seq !== languageSeq) return;
	if (!(await loadLanguage(code, seq))) return;
	await fetchState(seq);
}

function renderRules() {
	const body = document.getElementById("rules-body");
	const titleEl = document.getElementById("rules-title");
	const closeBtn = document.getElementById("rules-close-btn");
	const rules = i18n?.rules;
	if (!body || !rules?.sections) return;
	if (titleEl) titleEl.textContent = rules.title || "";
	if (closeBtn) closeBtn.textContent = rules.close || "Close";
	body.innerHTML = "";
	for (const section of rules.sections) {
		const wrap = document.createElement("section");
		const h = document.createElement("h4");
		h.textContent = section.h;
		const b = document.createElement("p");
		b.textContent = section.b;
		wrap.append(h, b);
		body.appendChild(wrap);
	}
}

let rulesReturnFocus = null;
function onRulesKeydown(e) {
	if (e.key === "Escape") closeRules();
}
function openRules() {
	const modal = document.getElementById("rules-modal");
	if (!modal) return;
	rulesReturnFocus = document.activeElement;
	renderRules();
	modal.style.display = "block";
	document.addEventListener("keydown", onRulesKeydown);
	document.getElementById("rules-close-btn")?.focus();
}
function closeRules() {
	const modal = document.getElementById("rules-modal");
	if (modal) modal.style.display = "none";
	document.removeEventListener("keydown", onRulesKeydown);
	if (rulesReturnFocus?.focus) rulesReturnFocus.focus();
	rulesReturnFocus = null;
	storageSet(RULES_SEEN_KEY, "1");
}
function maybeOpenRules() {
	const params = new URLSearchParams(window.location.search);
	if (params.get("rules") === "1" || !storageGet(RULES_SEEN_KEY)) openRules();
}

function translateDOM() {
	if (!i18n.titles) return;
	for (const el of document.querySelectorAll("[data-i18n]")) {
		el.textContent = i18n.titles[el.dataset.i18n] || el.textContent;
	}
	const langSelectEl = document.getElementById("lang-select");
	if (langSelectEl) langSelectEl.setAttribute("aria-label", t("Język"));
	const themeSelectEl = document.getElementById("theme-select");
	if (themeSelectEl) themeSelectEl.setAttribute("aria-label", t("Motyw"));
}

// Theme switching
const themeSelect = document.getElementById("theme-select");
const THEME_KEY = "erlobiznes-theme";
const THEMES = ["paper", "dark", "light", "retro"];

function applyTheme(theme) {
	const active = THEMES.includes(theme) ? theme : "paper";
	document.documentElement.dataset.theme = active;
	if (themeSelect) themeSelect.value = active;
}

applyTheme(localStorage.getItem(THEME_KEY));

if (themeSelect) {
	themeSelect.addEventListener("change", () => {
		applyTheme(themeSelect.value);
		localStorage.setItem(THEME_KEY, themeSelect.value);
	});
}

const langSelect = document.getElementById("lang-select");
if (langSelect) {
	langSelect.value = currentLang;
	langSelect.addEventListener("change", () => setLanguage(langSelect.value));
}
document.getElementById("rules-btn")?.addEventListener("click", openRules);
document.getElementById("rules-close-btn")?.addEventListener("click", closeRules);
document.getElementById("rules-modal")?.addEventListener("click", (e) => {
	if (e.target.id === "rules-modal") closeRules();
});

// Initial load
async function initApp() {
	const seq = ++languageSeq;
	await postLanguage(currentLang);
	if (seq !== languageSeq) return;
	if (!(await loadLanguage(currentLang, seq))) return;
	await fetchState(seq);
	if (seq !== languageSeq) return;
	maybeOpenRules();
}
initApp();

// Mortgage buttons
document.addEventListener("click", async (e) => {
	if (!gameState) return;
	const chip = e.target.closest(".property-chip");
	if (!chip) return;
	const propId = Number.parseInt(chip.dataset.propId);
	if (Number.isNaN(propId)) return;

	const player = gameState.players[gameState.current_player_idx];
	const prop = player.properties.find((p) => p.id === propId);
	if (!prop) return;

	if (prop.mortgaged) {
		if (!confirm(t("unmortgage_confirm", { name: displayName(prop) }))) return;
		const res = await langFetch("/unmortgage", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ player_idx: gameState.current_player_idx, property_id: propId }),
		});
		const data = await res.json();
		if (data.state) gameState = data.state;
		if (data.messages) for (const m of data.messages) addLog(m);
		render();
	} else {
		if (!confirm(t("mortgage_confirm", { name: displayName(prop) }))) return;
		const res = await langFetch("/mortgage", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ player_idx: gameState.current_player_idx, property_id: propId }),
		});
		const data = await res.json();
		if (data.state) gameState = data.state;
		if (data.messages) for (const m of data.messages) addLog(m);
		render();
	}
});
