import fs from "node:fs";
import path from "node:path";
import { JSDOM } from "jsdom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const scriptPath = path.resolve(__dirname, "../src/erlobiznes/static/main.js");
const scriptContent = fs.readFileSync(scriptPath, "utf8");
const stylePath = path.resolve(__dirname, "../src/erlobiznes/static/style.css");
const styleContent = fs.readFileSync(stylePath, "utf8");

describe("main.js tests", () => {
	let dom;
	let window;
	let document;

	beforeEach(() => {
		// Mock HTML structure needed by main.js
		dom = new JSDOM(
			`
            <!DOCTYPE html>
            <html>
                <body>
                    <button id="roll-btn"></button>
                    <button id="reset-btn"></button>
                    <select id="theme-select"></select>
                    <div id="player-stats"></div>
                    <div id="game-log"></div>
                    <div id="board-container"></div>
                    <div id="dice-container"></div>
                    <div id="dice-visual"></div>
                    <div id="dice-total"></div>
                    <button id="trade-btn"></button>
                    <div id="trade-init-modal"></div>
                    <select id="trade-target-select"></select>
                    <select id="trade-action-select"></select>
                    <select id="trade-property-select"></select>
                    <input id="trade-price-input" type="number">
                    <button id="trade-init-send"></button>
                    <button id="trade-init-cancel"></button>
                    <div id="trade-respond-modal"></div>
                    <p id="trade-respond-text"></p>
                    <div id="trade-counter-section"></div>
                    <input id="trade-counter-price" type="number">
                    <button id="trade-btn-accept"></button>
                    <button id="trade-btn-reject"></button>
                    <button id="trade-btn-counter"></button>
                    <button id="trade-btn-send-counter"></button>
                    <div id="buy-modal"></div>
                    <p id="buy-modal-text"></p>
                    <button id="buy-accept"></button>
                    <button id="buy-decline"></button>
                    <button id="buy-auction-btn"></button>
                    <button id="buy-try-btn"></button>
                    <div id="buy-mortgage-section"></div>
                    <div id="buy-mortgage-list"></div>
                    <div id="payment-modal"></div>
                    <p id="payment-modal-text"></p>
                    <div id="payment-mortgage-list"></div>
                    <div id="payment-buildings-section"></div>
                    <div id="payment-buildings-list"></div>
                    <button id="payment-resolve-btn"></button>
                    <div id="auction-modal"></div>
                    <p id="auction-text"></p>
                    <span id="auction-current-bid"></span>
                    <div id="auction-bid-section"></div>
                    <input id="auction-bid-input" type="number">
                    <button id="auction-bid-btn"></button>
                    <button id="auction-pass-btn"></button>
                    <div id="game-over-modal"></div>
                    <p id="game-over-text"></p>
                    <button id="game-over-reset"></button>
                    <div id="info-modal"><div id="info-modal-kicker"></div><h3 id="info-modal-title"></h3><p id="info-modal-text"></p><button id="info-ok-btn"></button></div>
                    <div id="rent-claim-modal"></div>
                    <p id="rent-claim-text"></p>
                    <button id="rent-claim-btn"></button>
                    <button id="rent-forgo-btn"></button>
                    <div id="build-panel"></div>
                    <div id="build-list"></div>
                    <button id="end-timed-btn"></button>
                    <button id="rules-btn"></button>
                    <select id="lang-select"><option value="pl">Polski</option><option value="en">English</option><option value="es">Español</option><option value="de">Deutsch</option><option value="zh">中文</option></select>
                    <div id="rules-modal"><h3 id="rules-title"></h3><div id="rules-body"></div><button id="rules-close-btn"></button></div>
                </body>
            </html>
        `,
			{ runScripts: "dangerously", resources: "usable", url: "http://localhost" },
		);

		window = dom.window;
		document = window.document;
		global.document = document;
		global.window = window;
		const mockFetch = vi.fn().mockImplementation(() =>
			Promise.resolve({
				json: () =>
					Promise.resolve({
						players: [],
						board: Array(40).fill({ name: "Field", type: "city" }),
					}),
			}),
		);
		global.fetch = mockFetch;
		window.fetch = mockFetch;
		// NOTE: do not assign `global.setTimeout = window.setTimeout` here.
		// jsdom's timerInitializationSteps calls Node's global setTimeout
		// internally, so overwriting it with window.setTimeout recurses
		// (RangeError) on the first timer any pawn animation schedules.
		global.HTMLElement = window.HTMLElement;
		global.Node = window.Node;

		// Execute the script
		const scriptElement = document.createElement("script");
		scriptElement.textContent = scriptContent;
		document.body.appendChild(scriptElement);
	});

	it("should have basic elements defined", () => {
		expect(document.getElementById("roll-btn")).toBeDefined();
	});

	it("renderDiceVisual should create die elements", () => {
		// We need to access functions from window if they are defined globally
		const renderDiceVisual = window.renderDiceVisual;
		expect(renderDiceVisual).toBeDefined();

		renderDiceVisual([[3, 4]]);
		const diceVisual = document.getElementById("dice-visual");
		const dice = diceVisual.querySelectorAll(".die");
		expect(dice.length).toBe(2);
		expect(dice[0].className).toContain("die-3");
		expect(dice[1].className).toContain("die-4");
	});

	it("renderDiceVisual should handle multiple pairs", () => {
		window.renderDiceVisual([
			[3, 4],
			[2, 2],
		]);
		const diceVisual = document.getElementById("dice-visual");
		const dice = diceVisual.querySelectorAll(".die");
		expect(dice.length).toBe(4);
		expect(dice[3].className).toContain("die-2");
	});

	it("renderDiceVisual builds a 6-face cube per die", () => {
		window.renderDiceVisual([[3, 4]]);
		for (const die of document.querySelectorAll(".die")) {
			const faces = die.querySelectorAll(".die-cube .face");
			expect(faces.length).toBe(6);
			for (let f = 1; f <= 6; f++) {
				expect(die.querySelector(`.face-${f}`)).not.toBeNull();
			}
			expect(die.querySelector(".die-shadow")).toBeNull(); // shadow is on the roll wrapper
			expect(die.parentElement.className).toContain("die-roll");
			expect(die.parentElement.querySelector(".die-shadow")).not.toBeNull();
		}
	});

	it("renderDiceVisual final orientation matches rolled value (mod 360)", () => {
		const expected = { 1: [0, 0], 2: [-90, 0], 3: [0, -90], 4: [0, 90], 5: [90, 0], 6: [0, 180] };
		const mod360 = (deg) => ((deg % 360) + 360) % 360;
		window.renderDiceVisual([
			[1, 2],
			[3, 4],
			[5, 6],
		]);
		const dice = document.querySelectorAll(".die");
		expect(dice.length).toBe(6);
		dice.forEach((die, i) => {
			const val = (i % 6) + 1;
			const wrap = die.parentElement;
			const toX = Number.parseInt(wrap.style.getPropertyValue("--to-x"), 10);
			const toY = Number.parseInt(wrap.style.getPropertyValue("--to-y"), 10);
			const [faceX, faceY] = expected[val];
			expect(mod360(toX)).toBe(mod360(faceX));
			expect(mod360(toY)).toBe(mod360(faceY));
			expect(wrap.style.getPropertyValue("--face-x")).toBe(`${faceX}deg`);
			expect(wrap.style.getPropertyValue("--face-y")).toBe(`${faceY}deg`);
		});
	});

	it("renderDiceVisual returns tumble duration covering both dice", () => {
		const rollMs = window.renderDiceVisual([[3, 4]]);
		// second die starts later and runs longer than the first
		expect(rollMs).toBeGreaterThan(1100);
	});

	it("validateBoard should log error if fields are not 40", () => {
		const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
		window.validateBoard();
		expect(consoleSpy).toHaveBeenCalledWith(expect.stringContaining("Expected 40 fields"));
		consoleSpy.mockRestore();
	});
	it("updateMarkers should apply ownership classes", () => {
		// Mock gameState with a player owning a property
		window.gameState = {
			players: [
				{
					name: "Player 1",
					position: 0,
					properties: [{ name: "Field 1" }],
					in_jail: false,
				},
			],
			board: [
				{ name: "Field 0", type: "start" },
				{ name: "Field 1", type: "city", country: "grecja" },
			],
			current_player_idx: 0,
		};

		// Render board first
		window.renderBoard();

		// Update markers
		window.updateMarkers();

		const field1 = document.getElementById("field-1");
		expect(field1.className).toContain("owned-p0");
	});

	it("updateMarkers builds a pawn piece (not a dot) per player", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, properties: [], in_jail: false },
				{ name: "B", position: 1, properties: [], in_jail: true },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		window.updateMarkers();

		expect(document.querySelectorAll(".player-marker").length).toBe(2);
		// Look up by data-player: DOM order follows the grid, not player order
		for (const idx of [0, 1]) {
			const marker = document.querySelector(`.player-marker[data-player="${idx}"]`);
			expect(marker.classList.contains(`player-${idx}`)).toBe(true);
			expect(marker.parentElement.id).toBe(`field-${idx}`);
			// silhouette parts, ground shadow and the player number on the body
			expect(marker.querySelector(".pawn-head")).not.toBeNull();
			expect(marker.querySelector(".pawn-body")).not.toBeNull();
			expect(marker.querySelector(".pawn-base")).not.toBeNull();
			expect(marker.querySelector(".pawn-shadow")).not.toBeNull();
			expect(marker.querySelector(".pawn-number").textContent).toBe(String(idx + 1));
			expect(marker.getAttribute("aria-label")).toContain(idx === 0 ? "A" : "B");
		}
		expect(
			document.querySelector('.player-marker[data-player="0"]').classList.contains("active-p"),
		).toBe(true);
		expect(
			document.querySelector('.player-marker[data-player="1"]').classList.contains("in-jail"),
		).toBe(true);
	});

	it("updateMarkers reuses pawn nodes and offsets shared fields", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 5, properties: [], in_jail: false },
				{ name: "B", position: 5, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		window.updateMarkers();
		const first = document.querySelector('.player-marker[data-player="0"]');
		const slot0 = first.style.getPropertyValue("--slot-x");

		window.updateMarkers();
		// Same DOM node reused (FLIP slide needs persistence), still one per player
		expect(document.querySelector('.player-marker[data-player="0"]')).toBe(first);
		expect(document.querySelectorAll(".player-marker").length).toBe(2);
		// Shared field: pawns get different side-by-side slots, not stacked
		const second = document.querySelector('.player-marker[data-player="1"]');
		expect(second.style.getPropertyValue("--slot-x")).not.toBe(slot0);
		expect(first.parentElement).toBe(second.parentElement);
	});

	it("updateMarkers scales the pawn down on short fields", () => {
		window.gameState = {
			players: [{ name: "A", position: 0, properties: [], in_jail: false }],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		const field = document.getElementById("field-0");
		Object.defineProperty(field, "clientHeight", { configurable: true, value: 35 });
		Object.defineProperty(field, "clientWidth", { configurable: true, value: 69 });
		window.updateMarkers();
		const marker = document.querySelector('.player-marker[data-player="0"]');
		const scale = Number(marker.style.getPropertyValue("--pawn-scale"));
		expect(scale).toBeGreaterThan(0.4);
		expect(scale).toBeLessThan(0.5);
		expect(marker.classList.contains("pawn-small")).toBe(true);

		// Tall field: natural size, number stays visible
		Object.defineProperty(field, "clientHeight", { configurable: true, value: 79 });
		window.updateMarkers();
		expect(Number(marker.style.getPropertyValue("--pawn-scale"))).toBeCloseTo(1, 1);
		expect(marker.classList.contains("pawn-small")).toBe(false);

		// Very large field (2K fullscreen): grows, but capped
		Object.defineProperty(field, "clientHeight", { configurable: true, value: 125 });
		window.updateMarkers();
		expect(marker.style.getPropertyValue("--pawn-scale")).toBe("1.35");
	});

	it("fitFieldLabels shrinks only labels with long words", () => {
		window.gameState = {
			players: [],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		const board = document.getElementById("board-container");
		Object.defineProperty(board, "clientWidth", { configurable: true, value: 1100 });
		const short = document.getElementById("field-0");
		const long = document.getElementById("field-1");
		short.querySelector("span").textContent = "Szansa";
		long.querySelector("span").textContent = "Podatek od wzbogacenia";
		for (const f of [short, long]) {
			Object.defineProperty(f, "clientWidth", { configurable: true, value: 100 });
		}

		window.fitFieldLabels();

		const shortPx = Number.parseFloat(short.style.fontSize);
		const longPx = Number.parseFloat(long.style.fontSize);
		expect(shortPx).toBeGreaterThan(longPx);
		// Longest word must fit the cell: 11 chars * ~0.72em <= 92px content
		expect(longPx).toBeLessThanOrEqual(92 / (11 * 0.72));
	});

	it("fitFieldLabels skips compact fields, clips labels and keeps titles", () => {
		window.gameState = {
			players: [],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		const board = document.getElementById("board-container");
		Object.defineProperty(board, "clientWidth", { configurable: true, value: 1100 });
		const compact = document.getElementById("field-0");
		compact.classList.add("compact");
		compact.style.fontSize = "12px";
		compact.querySelector("span").textContent = "WODOCIĄGI";
		Object.defineProperty(compact, "clientWidth", { configurable: true, value: 44 });

		window.fitFieldLabels();

		// Compact fields keep their CSS font size but still expose the full name
		expect(compact.style.fontSize).toBe("");
		expect(compact.title).toBe("WODOCIĄGI");
		expect(compact.querySelector("span").title).toBe("WODOCIĄGI");
		// Labels clip instead of breaking mid-word (no overflow-wrap: anywhere)
		expect(styleContent).not.toContain("overflow-wrap: anywhere");
		expect(styleContent).toMatch(/\.field > span \{[^}]*overflow: hidden;/s);
	});

	it("fitFieldLabels scales its cap with root font size (4K boards)", () => {
		window.gameState = {
			players: [],
			board: Array(40).fill({ name: "Start", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		const board = document.getElementById("board-container");
		Object.defineProperty(board, "clientWidth", { configurable: true, value: 2100 });
		document.documentElement.style.fontSize = "20px";
		const field = document.getElementById("field-0");
		Object.defineProperty(field, "clientWidth", { configurable: true, value: 187 });

		window.fitFieldLabels();

		// Root 20px -> 1.4rem cap = 28px (was hardcoded 22.4px)
		expect(Number.parseFloat(field.style.fontSize)).toBeCloseTo(28, 1);
	});

	it("updateMarkers removes a marker when its position has no field", () => {
		window.gameState = {
			players: [{ name: "A", position: 0, properties: [], in_jail: false }],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		window.updateMarkers();
		expect(document.querySelectorAll(".player-marker").length).toBe(1);

		window.gameState.players[0].position = 999;
		window.updateMarkers();
		expect(document.querySelectorAll(".player-marker").length).toBe(0);
	});

	it("updateMarkers sets up a FLIP slide for the walking pawn", () => {
		window.gameState = {
			players: [{ name: "A", position: 0, properties: [], in_jail: false }],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		window.updateMarkers();
		const marker = document.querySelector('.player-marker[data-player="0"]');
		// jsdom rects are all zero; fake geometry so the slide has a delta
		marker.getBoundingClientRect = () => ({
			left: marker.parentElement.id === "field-1" ? 10 : 100,
			top: 0,
			width: 1,
			height: 1,
			right: 0,
			bottom: 0,
		});

		window.gameState.players[0].position = 1;
		window.updateMarkers(0, 0);
		expect(marker.parentElement.id).toBe("field-1");
		expect(marker.style.transition).toContain("transform 160ms");
		expect(marker._flipToken).toBe(1);
	});

	it("animateMovement walks the pawn to the end field and settles", async () => {
		// Wait for the script's initial loadLanguage().then(fetchState) to
		// finish: it replaces window.gameState with the mock payload and would
		// clobber the state set below during the awaited walk.
		await vi.waitFor(() => {
			expect(window.gameState).not.toBeNull();
		});
		window.gameState = {
			players: [{ name: "A", position: 0, properties: [], in_jail: false }],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};
		window.renderBoard();
		window.updateMarkers();

		await window.animateMovement(0, 0, 3);

		expect(window.gameState.players[0].position).toBe(3);
		const marker = document.querySelector('.player-marker[data-player="0"]');
		expect(marker.parentElement.id).toBe("field-3");
		expect(marker.classList.contains("moving")).toBe(false);
		expect(marker.classList.contains("hopping")).toBe(false);
		expect(marker.classList.contains("just-landed")).toBe(true);
		// Landing settle survives a plain re-render (rollDice renders right after)
		window.updateMarkers();
		expect(
			document.querySelector('.player-marker[data-player="0"]').classList.contains("just-landed"),
		).toBe(true);
	});

	it("checkAuctionState shows modal when auction active", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			active_auction: {
				field: 3,
				starting_price: 60,
				current_bid: 0,
				current_bidder: null,
				auction_turn: 0,
				pass_count: 0,
			},
		};

		window.checkAuctionState();

		const modal = document.getElementById("auction-modal");
		expect(modal.style.display).toBe("block");
	});

	it("checkAuctionState hides modal when no auction", () => {
		window.gameState = {
			players: [{ name: "A", position: 0, money: 3000, properties: [], in_jail: false }],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			active_auction: null,
		};

		window.checkAuctionState();

		const modal = document.getElementById("auction-modal");
		expect(modal.style.display).toBe("none");
	});

	it("checkAuctionState hides modal when not my turn", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			active_auction: {
				field: 3,
				starting_price: 60,
				current_bid: 0,
				current_bidder: null,
				auction_turn: 1,
				pass_count: 0,
			},
		};

		window.checkAuctionState();

		const modal = document.getElementById("auction-modal");
		expect(modal.style.display).toBe("none");
	});

	it("checkAuctionState shows bid buttons only on my turn", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			active_auction: {
				field: 3,
				starting_price: 60,
				current_bid: 0,
				current_bidder: null,
				auction_turn: 0,
				pass_count: 0,
			},
		};

		window.checkAuctionState();

		expect(document.getElementById("auction-bid-btn").style.display).toBe("block");
		expect(document.getElementById("auction-pass-btn").style.display).toBe("block");

		// Now set to other player's turn
		window.gameState.active_auction.auction_turn = 1;
		window.checkAuctionState();

		expect(document.getElementById("auction-bid-btn").style.display).toBe("none");
		expect(document.getElementById("auction-pass-btn").style.display).toBe("none");
	});

	it("checkAuctionState hides bid controls but allows pass when jailed", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: true },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 1,
			active_auction: {
				field: 3,
				starting_price: 60,
				current_bid: 0,
				current_bidder: null,
				auction_turn: 1,
				pass_count: 0,
			},
		};

		window.checkAuctionState();

		expect(document.getElementById("auction-modal").style.display).toBe("block");
		expect(document.getElementById("auction-bid-section").style.display).toBe("none");
		expect(document.getElementById("auction-bid-btn").style.display).toBe("none");
		expect(document.getElementById("auction-pass-btn").style.display).toBe("block");
	});

	it("checkAuctionState sets input value and min to starting_price when no bids", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			active_auction: {
				field: 3,
				starting_price: 150,
				current_bid: 0,
				current_bidder: null,
				auction_turn: 0,
				pass_count: 0,
			},
		};

		window.checkAuctionState();

		const input = document.getElementById("auction-bid-input");
		expect(Number(input.value)).toBe(150);
		expect(Number(input.min)).toBe(150);
	});

	it("checkAuctionState sets input value and min to current_bid+1 after bids", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			active_auction: {
				field: 3,
				starting_price: 150,
				current_bid: 200,
				current_bidder: 1,
				auction_turn: 0,
				pass_count: 0,
			},
		};

		window.checkAuctionState();

		const input = document.getElementById("auction-bid-input");
		expect(Number(input.value)).toBe(201);
		expect(Number(input.min)).toBe(201);
	});

	it("updateTradeProperties excludes mortgaged and built properties", () => {
		const target = document.getElementById("trade-target-select");
		target.innerHTML = '<option value="1">B</option>';
		target.value = "1";
		const action = document.getElementById("trade-action-select");
		action.innerHTML = '<option value="sell">Sell</option>';
		action.value = "sell";
		window.gameState = {
			players: [
				{
					name: "A",
					position: 0,
					money: 3000,
					in_jail: false,
					properties: [
						{ id: 1, name: "Unbuilt", display_name: "Unbuilt", mortgaged: false },
						{ id: 2, name: "Built", display_name: "Built", mortgaged: false, houses: 1 },
						{ id: 3, name: "Hotel", display_name: "Hotel", mortgaged: false, hotel: true },
						{ id: 4, name: "Mortgaged", display_name: "Mortgaged", mortgaged: true },
					],
				},
				{ name: "B", position: 0, money: 3000, in_jail: false, properties: [] },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
		};

		window.updateTradeProperties();

		const options = [...document.querySelectorAll("#trade-property-select option")].map(
			(o) => o.value,
		);
		expect(options).toEqual(["Unbuilt"]);
	});

	it("checkPurchaseState shows modal when pending", () => {
		window.gameState = {
			players: [{ name: "A", position: 0, money: 3000, properties: [], in_jail: false }],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			pending_purchase: { field: 3, price: 120, player_idx: 0 },
			game_over: false,
		};

		window.checkPurchaseState();

		const modal = document.getElementById("buy-modal");
		expect(modal.style.display).toBe("block");
		const text = document.getElementById("buy-modal-text").textContent;
		expect(text).toContain("120");
	});

	it("checkGameOverState shows modal when game over", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: -100, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			game_over: true,
			winner: "A",
		};

		window.checkGameOverState();

		const modal = document.getElementById("game-over-modal");
		expect(modal.style.display).toBe("block");
		expect(document.getElementById("game-over-text").textContent).toContain("A");
	});

	it("showInfoPopup shows popup info and resolves on OK", async () => {
		const modal = document.getElementById("info-modal");
		const done = window.showInfoPopup({
			kicker: "Szansa",
			title: "Mandat za szybką jazdę",
			message: "Płacisz 30 $.",
		});

		expect(modal.style.display).toBe("block");
		expect(document.getElementById("info-modal-kicker").textContent).toBe("Szansa");
		expect(document.getElementById("info-modal-title").textContent).toBe("Mandat za szybką jazdę");
		expect(document.getElementById("info-modal-text").textContent).toBe("Płacisz 30 $.");

		document.getElementById("info-ok-btn").click();
		await done;
		expect(modal.style.display).toBe("none");
	});

	it("checkPaymentState shows a card-charge payment modal", () => {
		window.gameState = {
			players: [
				{
					name: "A",
					position: 0,
					money: 50,
					properties: [],
					in_jail: false,
				},
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			pending_payment: {
				player_idx: 0,
				amount: 200,
				recipient_idx: null,
				reason: "card",
			},
		};

		window.checkPaymentState();

		expect(document.getElementById("payment-modal").style.display).toBe("block");
		expect(document.getElementById("payment-modal-text").textContent).toContain("200");
		expect(document.getElementById("payment-modal-text").textContent).toContain("Szansy");
	});

	it("checkPaymentState sells buildings then refreshes mortgage options", async () => {
		await vi.waitFor(() => {
			expect(window.gameState).not.toBeNull();
		});
		const board = [
			{ id: 2, name: "Saloniki", display_name: "Saloniki", type: "city", country: "Grecja" },
			{ id: 4, name: "Ateny", display_name: "Ateny", type: "city", country: "Grecja" },
			{
				id: 6,
				name: "Koleje Południowe",
				display_name: "Koleje Południowe",
				type: "railway",
			},
		];
		let houses = 2;
		const makeState = () => ({
			players: [
				{
					name: "A",
					position: 0,
					money: 50,
					in_jail: false,
					properties: [
						{
							id: 2,
							name: "Saloniki",
							display_name: "Saloniki",
							type: "city",
							country: "Grecja",
							mortgaged: false,
							houses,
							hotel: false,
							house_cost: 100,
							mortgage_value: 60,
						},
						{
							id: 4,
							name: "Ateny",
							display_name: "Ateny",
							type: "city",
							country: "Grecja",
							mortgaged: false,
							houses: 0,
							hotel: false,
							house_cost: 100,
							mortgage_value: 60,
						},
						{
							id: 6,
							name: "Koleje Południowe",
							display_name: "Koleje Południowe",
							type: "railway",
							mortgaged: false,
							mortgage_value: 200,
						},
					],
				},
				{ name: "B", position: 0, money: 3000, in_jail: false, properties: [] },
			],
			board,
			current_player_idx: 0,
			game_over: false,
			bank_houses: 30,
			pending_payment: {
				player_idx: 0,
				amount: 300,
				recipient_idx: null,
				reason: "card",
			},
		});
		let current = makeState();
		const requests = [];
		const mockFetch = vi.fn(async (url, opts = {}) => {
			requests.push({ url: String(url), opts });
			if (String(url).includes("/sell-building")) {
				houses -= 1;
				current = makeState();
				return {
					json: async () => ({ state: current, messages: ["Sprzedano budynek"] }),
				};
			}
			if (String(url).includes("/mortgage")) {
				current = makeState();
				return {
					json: async () => ({ state: current, messages: ["Zastawiono"] }),
				};
			}
			if (String(url).includes("/state")) {
				return { json: async () => current };
			}
			return { json: async () => ({}) };
		});
		global.fetch = mockFetch;
		window.fetch = mockFetch;

		window.gameState = current;
		window.checkPaymentState();
		expect(document.getElementById("payment-modal").style.display).toBe("block");
		const buildingsSection = document.getElementById("payment-buildings-section");
		expect(buildingsSection.style.display).toBe("block");
		expect(document.querySelectorAll("#payment-buildings-list button").length).toBe(1);
		expect(document.querySelector("#payment-buildings-list").textContent).toContain("🏠2");
		// Built city group has no dead Mortgage buttons; railway is still available.
		expect(document.querySelectorAll("#payment-mortgage-list button").length).toBe(1);
		expect(document.getElementById("payment-mortgage-list").textContent).toContain("Koleje");

		document.querySelector("#payment-buildings-list button").click();
		await vi.waitFor(() => {
			expect(document.querySelector("#payment-buildings-list").textContent).toContain("🏠1");
		});
		const sellReq = requests.find((r) => r.url.includes("/sell-building"));
		expect(sellReq).toBeDefined();
		expect(JSON.parse(sellReq.opts.body)).toEqual({ player_idx: 0, property_id: 2 });
		expect(document.getElementById("game-log").textContent).toContain("Sprzedano budynek");
		expect(document.getElementById("payment-modal").style.display).toBe("block");
		expect(document.getElementById("payment-resolve-btn").disabled).toBe(false);

		document.querySelector("#payment-buildings-list button").click();
		await vi.waitFor(() => {
			expect(buildingsSection.style.display).toBe("none");
		});
		// After all buildings are sold, the group cities become mortgageable.
		expect(document.querySelectorAll("#payment-mortgage-list button").length).toBe(3);
		document.querySelector("#payment-mortgage-list button").click();
		await vi.waitFor(() => {
			expect(requests.some((r) => r.url.includes("/mortgage"))).toBe(true);
		});
	});

	it("payment modal sells a hotel outright when the bank lacks houses", async () => {
		await vi.waitFor(() => {
			expect(window.gameState).not.toBeNull();
		});
		const board = [
			{ id: 2, name: "Saloniki", display_name: "Saloniki", type: "city", country: "Grecja" },
			{ id: 4, name: "Ateny", display_name: "Ateny", type: "city", country: "Grecja" },
		];
		const makeState = () => ({
			players: [
				{
					name: "A",
					position: 0,
					money: 0,
					in_jail: false,
					properties: [
						{
							id: 2,
							name: "Saloniki",
							display_name: "Saloniki",
							type: "city",
							country: "Grecja",
							mortgaged: false,
							houses: 0,
							hotel: true,
							house_cost: 100,
							mortgage_value: 60,
						},
						{
							id: 4,
							name: "Ateny",
							display_name: "Ateny",
							type: "city",
							country: "Grecja",
							mortgaged: false,
							houses: 0,
							hotel: false,
							house_cost: 100,
							mortgage_value: 60,
						},
					],
				},
				{ name: "B", position: 0, money: 3000, in_jail: false, properties: [] },
			],
			board,
			current_player_idx: 0,
			game_over: false,
			bank_houses: 0,
			pending_payment: {
				player_idx: 0,
				amount: 200,
				recipient_idx: null,
				reason: "card",
			},
		});
		let current = makeState();
		const mockFetch = vi.fn(async (url) => {
			if (String(url).includes("/sell-building")) {
				current.players[0].properties[0].hotel = false;
				return { json: async () => ({ state: current, messages: ["Hotel sprzedany"] }) };
			}
			if (String(url).includes("/state")) return { json: async () => current };
			return { json: async () => ({}) };
		});
		global.fetch = mockFetch;
		window.fetch = mockFetch;

		window.gameState = current;
		window.checkPaymentState();
		const list = document.getElementById("payment-buildings-list");
		const btn = list.querySelector("button");
		expect(btn.disabled).toBe(false);
		expect(list.textContent).toContain("+250$");
		expect(document.getElementById("payment-mortgage-list").textContent).toContain("Brak");
	});

	it("updateBuildings draws toy houses and a hotel on board fields", () => {
		const board = Array.from({ length: 40 }, (_, i) => ({
			id: i + 1,
			name: `F${i}`,
			display_name: `F${i}`,
			type: "city",
		}));
		window.gameState = {
			players: [
				{
					name: "A",
					position: 0,
					in_jail: false,
					properties: [
						{ id: 2, name: "F1", type: "city", mortgaged: false, houses: 3, hotel: false },
						{ id: 3, name: "F2", type: "city", mortgaged: false, houses: 0, hotel: true },
					],
				},
			],
			board,
			current_player_idx: 0,
		};
		window.renderBoard();
		window.updateBuildings();

		const field1 = document.getElementById("field-1");
		const field2 = document.getElementById("field-2");
		expect(field1.classList.contains("has-buildings")).toBe(true);
		expect(field1.querySelectorAll(".toy-house:not(.hotel)")).toHaveLength(3);
		expect(field2.querySelectorAll(".toy-house.hotel")).toHaveLength(1);

		window.gameState.players[0].properties[0].houses = 0;
		window.updateBuildings();
		expect(field1.classList.contains("has-buildings")).toBe(false);
		expect(field1.querySelector(".field-buildings")).toBeNull();
	});

	it("renderBuildPanel hides build controls for mortgaged groups", () => {
		const board = Array.from({ length: 40 }, (_, i) => ({
			id: i + 1,
			name: `F${i}`,
			display_name: `F${i}`,
			type: i < 2 ? "city" : "tax",
			country: i < 2 ? "Grecja" : undefined,
		}));
		const propA = {
			id: 1,
			name: "F0",
			display_name: "F0",
			type: "city",
			country: "Grecja",
			mortgaged: false,
			houses: 0,
			hotel: false,
			house_cost: 50,
		};
		const propB = {
			id: 2,
			name: "F1",
			display_name: "F1",
			type: "city",
			country: "Grecja",
			mortgaged: true,
			houses: 0,
			hotel: false,
			house_cost: 50,
		};
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, in_jail: false, properties: [propA, propB] },
			],
			board,
			current_player_idx: 0,
			game_over: false,
		};

		window.renderBuildPanel();
		expect(document.getElementById("build-panel").style.display).toBe("none");

		propB.mortgaged = false;
		window.renderBuildPanel();
		expect(document.getElementById("build-panel").style.display).toBe("block");
	});

	it("renderBuildPanel disables non-proportional and unaffordable actions", () => {
		const board = [
			{ id: 1, name: "A", display_name: "A", type: "city", country: "Grecja" },
			{ id: 2, name: "B", display_name: "B", type: "city", country: "Grecja" },
		];
		const propA = {
			id: 1,
			name: "A",
			display_name: "A",
			type: "city",
			country: "Grecja",
			mortgaged: false,
			houses: 1,
			hotel: false,
			house_cost: 100,
		};
		const propB = {
			id: 2,
			name: "B",
			display_name: "B",
			type: "city",
			country: "Grecja",
			mortgaged: false,
			houses: 0,
			hotel: false,
			house_cost: 100,
		};
		window.gameState = {
			players: [
				{
					name: "A",
					position: 0,
					money: 50,
					in_jail: false,
					properties: [propA, propB],
				},
			],
			board,
			current_player_idx: 0,
			game_over: false,
			bank_houses: 32,
			bank_hotels: 12,
		};
		window.renderBuildPanel();
		const rows = document.querySelectorAll("#build-list > div");
		expect(rows).toHaveLength(2);
		// Both house builds are unaffordable; A has a higher level so B is
		// also non-proportional. Only A's sell button is valid.
		expect(rows[0].querySelectorAll("button")[0].disabled).toBe(true);
		expect(rows[0].querySelectorAll("button")[1].disabled).toBe(false);
		expect(rows[1].querySelectorAll("button")[0].disabled).toBe(true);
	});

	it("canSellPropertyBuilding blocks jailed debtors", () => {
		const prop = {
			id: 1,
			type: "city",
			country: "Grecja",
			houses: 1,
			hotel: false,
		};
		expect(window.canSellPropertyBuilding({ in_jail: true, properties: [prop] }, prop)).toBe(false);
		expect(window.canSellPropertyBuilding({ in_jail: false, properties: [prop] }, prop)).toBe(true);
	});

	it("checkRentClaimState shows modal when rent claim pending", () => {
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: false },
			],
			board: Array(40).fill({ name: "Field", type: "city" }),
			current_player_idx: 0,
			pending_rent_claim: { player_idx: 0, owner_idx: 1, amount: 20, field_name: "Saloniki" },
		};
		window.checkRentClaimState();
		const modal = document.getElementById("rent-claim-modal");
		expect(modal.style.display).toBe("block");
		expect(document.getElementById("rent-claim-text").textContent).toContain("20");

		window.gameState.pending_rent_claim = null;
		window.checkRentClaimState();
		expect(modal.style.display).toBe("none");
	});

	it("addLog prepends entries", () => {
		window.addLog("first");
		window.addLog("second");

		const log = document.getElementById("game-log");
		const entries = log.querySelectorAll(".log-entry");
		expect(entries.length).toBe(2);
		expect(entries[0].textContent).toBe("second");
		expect(entries[1].textContent).toBe("first");
	});

	it("normalizeLang maps aliases and defaults to pl", () => {
		expect(window.normalizeLang("esp")).toBe("es");
		expect(window.normalizeLang("GER")).toBe("de");
		expect(window.normalizeLang("mandarin")).toBe("zh");
		expect(window.normalizeLang("zh-CN")).toBe("zh");
		expect(window.normalizeLang("xx")).toBe("pl");
		expect(window.normalizeLang(null)).toBe("pl");
		expect(window.normalizeLang("cmn")).toBe("zh");
		expect(window.normalizeLang("español")).toBe("es");
		expect(window.normalizeLang("en_US")).toBe("en");
	});

	it("t substitutes params and falls back to titles/key", () => {
		window.i18n = {
			net_worth: "Net worth: {value} $",
			titles: { Handluj: "Trade" },
			trade: { invalid_data: "Invalid trade data!" },
			rent_claim_text: "{owner} claims {amount}$ from {payer} ({field})",
		};
		expect(window.t("net_worth", { value: 42 })).toBe("Net worth: 42 $");
		expect(window.t("Handluj")).toBe("Trade");
		expect(window.t("trade.invalid_data")).toBe("Invalid trade data!");
		expect(window.t("missing_key")).toBe("missing_key");
	});

	it("checkRentClaimState localizes field name by field_id at render time", () => {
		window.i18n = { rent_claim_text: "{owner} claims {amount}$ from {payer} ({field})" };
		window.gameState = {
			players: [
				{ name: "A", position: 0, money: 3000, properties: [], in_jail: false },
				{ name: "B", position: 0, money: 3000, properties: [], in_jail: false },
			],
			board: [{ id: 2, name: "Saloniki", display_name: "Salónica", type: "city" }],
			current_player_idx: 0,
			// field_name was rendered in Polish when the claim was created.
			pending_rent_claim: {
				player_idx: 0,
				owner_idx: 1,
				amount: 20,
				field_id: 2,
				field_name: "Saloniki",
			},
		};
		window.checkRentClaimState();
		expect(document.getElementById("rent-claim-text").textContent).toContain("Salónica");
		expect(document.getElementById("rent-claim-text").textContent).not.toContain("Saloniki");
		window.gameState.pending_rent_claim = null;
		window.checkRentClaimState();
	});

	it("renderBoard shows localized display_name and title when present", () => {
		window.gameState = {
			players: [],
			board: [{ name: "Saloniki", display_name: "Thessaloniki", type: "city", country: "Grecja" }],
			current_player_idx: 0,
		};
		window.renderBoard();
		expect(document.querySelector("#field-0 span").textContent).toBe("Thessaloniki");
		expect(document.getElementById("field-0").title).toBe("Thessaloniki");
		expect(document.querySelector("#field-0 span").title).toBe("Thessaloniki");
	});

	it("language switch rebuilds board with localized names", async () => {
		// Initial Polish render (boardLang = pl after first render).
		window.gameState = {
			players: [],
			board: [
				{ id: 1, name: "Start", type: "start" },
				{ id: 2, name: "Saloniki", type: "city", country: "Grecja" },
				{ id: 11, name: "Więzienie", type: "jail" },
			],
			current_player_idx: 0,
		};
		window.render();
		expect(document.querySelector("#field-1 span").textContent).toBe("Saloniki");

		// Backend now returns English display_names (via X-Erlo-Lang header).
		const englishState = {
			players: [],
			board: [
				{ id: 1, name: "Start", display_name: "Start", type: "start" },
				{ id: 2, name: "Saloniki", display_name: "Thessaloniki", type: "city", country: "Grecja" },
				{ id: 11, name: "Więzienie", display_name: "Jail", type: "jail" },
			],
			current_player_idx: 0,
		};
		const mockFetch = vi.fn((url) =>
			Promise.resolve({
				json: () => Promise.resolve(String(url).includes("/state") ? englishState : {}),
			}),
		);
		global.fetch = mockFetch;
		window.fetch = mockFetch;

		await window.setLanguage("en");

		expect(document.querySelector("#field-1 span").textContent).toBe("Thessaloniki");
		expect(document.querySelector("#field-2 span").textContent).toBe("Jail");
		expect(document.querySelector("#field-1").title).toBe("Thessaloniki");
	});

	it("postLanguage serializes rapid switches and skips superseded", async () => {
		// Let the script's initial postLanguage chain drain first.
		await vi.waitFor(() => {
			expect(window.gameState).not.toBeNull();
		});
		const calls = [];
		let releaseFirst;
		const firstGate = new Promise((resolve) => {
			releaseFirst = resolve;
		});
		let callCount = 0;
		const mockFetch = vi.fn((_url, opts) => {
			calls.push(JSON.parse(opts.body).lang);
			callCount += 1;
			const gate = callCount === 1 ? firstGate : Promise.resolve();
			return gate.then(() => ({ json: () => Promise.resolve({}) }));
		});
		global.fetch = mockFetch;
		window.fetch = mockFetch;

		const p1 = window.postLanguage("en");
		await vi.waitFor(() => {
			expect(calls).toEqual(["en"]);
		});
		const p2 = window.postLanguage("de");
		const p3 = window.postLanguage("zh");
		releaseFirst();
		await Promise.all([p1, p2, p3]);
		// "de" was superseded by "zh" while queued, so it is never sent.
		expect(calls).toEqual(["en", "zh"]);
	});

	it("rules screen renders translated sections and opens/closes", () => {
		window.i18n = {
			rules: {
				title: "Game rules",
				close: "Close",
				sections: [
					{ h: "Goal", b: "Be richest." },
					{ h: "Jail", b: "Skip 2 turns." },
				],
			},
		};
		window.renderRules();
		expect(document.getElementById("rules-title").textContent).toBe("Game rules");
		expect(document.querySelectorAll("#rules-body section").length).toBe(2);
		expect(document.querySelector("#rules-body h4").textContent).toBe("Goal");
		window.openRules();
		expect(document.getElementById("rules-modal").style.display).toBe("block");
		window.closeRules();
		expect(document.getElementById("rules-modal").style.display).toBe("none");
	});
});
