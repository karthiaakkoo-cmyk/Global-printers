/* ==========================================================================
   GLOBAL PRINTERS ERP - erp.js
   1. Sidebar toggle (mobile)       4. Print Costing live calculation
   2. Clickable table rows          5. Job form live preview
   3. Chart tooltips                6. Copy quote line
   ========================================================================== */
(function () {
    'use strict';

    /* ---------- 1. Header: dropdown menus + mobile menu ---------- */
    var body = document.body;

    function closeDropdowns(except) {
        document.querySelectorAll('[data-dropdown][aria-expanded="true"]').forEach(function (btn) {
            if (btn === except) return;
            btn.setAttribute('aria-expanded', 'false');
            var menu = btn.closest('.dropdown').querySelector('.dd-menu');
            if (menu) hideMenu(menu);
        });
    }

    // Bubble animation: the menu pops out like a bubble, the rows float up one by one,
    // and it shrinks back into the button when it closes (CSS: "Dropdown bubble").
    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    function showMenu(menu) {
        clearTimeout(menu._closeTimer);
        menu.classList.remove('dd-closing');
        Array.prototype.forEach.call(menu.children, function (row, i) { row.style.setProperty('--n', i); });
        menu.hidden = false;
    }
    function hideMenu(menu) {
        if (menu.hidden) return;
        if (reduceMotion) { menu.hidden = true; return; }
        menu.classList.add('dd-closing');
        clearTimeout(menu._closeTimer);
        menu._closeTimer = setTimeout(function () {
            menu.hidden = true;
            menu.classList.remove('dd-closing');
        }, 200);
    }

    document.querySelectorAll('[data-dropdown]').forEach(function (btn) {
        btn.addEventListener('click', function (e) {
            e.stopPropagation();
            var menu = btn.closest('.dropdown').querySelector('.dd-menu');
            var open = btn.getAttribute('aria-expanded') !== 'true';
            closeDropdowns(btn);
            btn.setAttribute('aria-expanded', String(open));
            if (open) showMenu(menu); else hideMenu(menu);
        });
    });
    document.addEventListener('click', function (e) {
        if (!e.target.closest('.dd-menu')) closeDropdowns();
    });
    // Menu names with a list under them (Master Data, Job Orders ...) open that list instead of a page
    document.querySelectorAll('a[data-pill-menu]').forEach(function (pill) {
        pill.addEventListener('click', function (e) {
            var caret = pill.closest('.dropdown').querySelector('[data-dropdown]');
            if (!caret) return;
            e.preventDefault();
            e.stopPropagation();
            caret.click();
        });
    });

    var navToggle = document.getElementById('navToggle');
    function setNav(open) {
        body.classList.toggle('nav-open', open);
        if (navToggle) navToggle.setAttribute('aria-expanded', String(open));
    }
    if (navToggle) navToggle.addEventListener('click', function () { setNav(!body.classList.contains('nav-open')); });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') { closeDropdowns(); setNav(false); }
    });

    /* ---------- Full screen (expand view) button next to the bell ---------- */
    var fsBtn = document.getElementById('fullscreenBtn');
    var root = document.documentElement;
    var canFullscreen = root.requestFullscreen || root.webkitRequestFullscreen;
    if (fsBtn && canFullscreen) {
        fsBtn.hidden = false;   // only shown where the browser supports it
        var isFull = function () { return !!(document.fullscreenElement || document.webkitFullscreenElement); };
        var sync = function () {
            var on = isFull();
            body.classList.toggle('is-fullscreen', on);
            fsBtn.setAttribute('aria-pressed', String(on));
            fsBtn.title = on ? 'Exit full screen (Esc)' : 'Full screen';
            fsBtn.setAttribute('aria-label', fsBtn.title);
        };
        fsBtn.addEventListener('click', function () {
            if (isFull()) {
                (document.exitFullscreen || document.webkitExitFullscreen).call(document);
            } else {
                var req = (root.requestFullscreen || root.webkitRequestFullscreen).call(root);
                if (req && req.catch) req.catch(function () {});
            }
        });
        document.addEventListener('fullscreenchange', sync);
        document.addEventListener('webkitfullscreenchange', sync);
        sync();
    }

    /* ---------- 2. List rows: only the blue links open a record; a click on the row selects it ----------
       Click again to unselect. Selecting text (drag) does not select the row. */
    document.querySelectorAll('tr[data-href]').forEach(function (row) {
        row.addEventListener('click', function (e) {
            if (e.target.closest('a, button, input, select, label, .ss')) return;
            var picked = window.getSelection && String(window.getSelection());
            if (picked && picked.trim()) return;
            var on = row.classList.toggle('row-selected');
            row.setAttribute('aria-selected', on ? 'true' : 'false');
        });
    });

    /* Page zoom (html { zoom: .8 } on computers): getBoundingClientRect() gives screen pixels, but a
       left / top we set is zoomed again. zoomOf() = the page zoom, so screen px / zoomOf() = CSS px. */
    var zoomOf = function () {
        var z = parseFloat(getComputedStyle(document.documentElement).zoom);
        return z > 0.2 && z < 5 ? z : 1;
    };

    /* ---------- 3. Tooltips for chart marks ([data-tip]) ---------- */
    var tip = document.createElement('div');
    tip.className = 'tooltip';
    tip.hidden = true;
    document.body.appendChild(tip);

    function showTip(el) {
        tip.textContent = el.dataset.tip;
        tip.hidden = false;
        var r = el.getBoundingClientRect(), z = zoomOf(el);
        // page (document) position in CSS px: screen px / zoom + scroll
        var sx = window.scrollX / z, sy = window.scrollY / z;
        var top = r.top / z + sy - tip.offsetHeight - 8;
        var left = (r.left + r.width / 2) / z + sx - tip.offsetWidth / 2;
        tip.style.top = Math.max(top, sy + 4) + 'px';
        tip.style.left = Math.max(8, Math.min(left, sx + window.innerWidth / z - tip.offsetWidth - 8)) + 'px';
    }
    document.querySelectorAll('[data-tip]').forEach(function (el) {
        el.addEventListener('mouseenter', function () { showTip(el); });
        el.addEventListener('focus', function () { showTip(el); });
        el.addEventListener('mouseleave', function () { tip.hidden = true; });
        el.addEventListener('blur', function () { tip.hidden = true; });
    });

    /* ---------- 4. Print Costing: recalculate as you type ---------- */
    var costingForm = document.getElementById('costingForm');
    if (costingForm) {
        var status = document.getElementById('calcStatus');
        var timer = null;
        var lastRequest = 0;

        function recalc() {
            var params = new URLSearchParams(new FormData(costingForm));
            params.set('format', 'json');
            var requestId = ++lastRequest;
            fetch(costingForm.dataset.calcUrl + '?' + params.toString(), { headers: { 'Accept': 'application/json' } })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    if (requestId !== lastRequest) return; // a newer request is on its way
                    costingForm.querySelectorAll('.input-row.has-error').forEach(function (row) { row.classList.remove('has-error'); });
                    if (!data.ok) {
                        Object.keys(data.errors || {}).forEach(function (name) {
                            var input = costingForm.querySelector('[name="' + name + '"]');
                            var row = input && input.closest('.input-row');
                            if (row) row.classList.add('has-error');
                        });
                        status.textContent = 'Some values are missing or not valid (marked in red).';
                        return;
                    }
                    status.textContent = '';
                    var r = data.result;
                    document.querySelectorAll('[data-out]').forEach(function (el) {
                        if (r[el.dataset.out] !== undefined) el.textContent = r[el.dataset.out];
                    });
                    document.querySelectorAll('[data-out-href]').forEach(function (el) {
                        el.href = r[el.dataset.outHref];
                    });
                    // Extra components: only rows with an amount get a cost, in order
                    var costs = r.extra_costs.slice();
                    document.querySelectorAll('[data-extra]').forEach(function (cell) {
                        var amount = costingForm.querySelector('[name="extra_amount_' + cell.dataset.extra + '"]');
                        cell.textContent = amount && parseFloat(amount.value) > 0 ? costs.shift() : '₹0';
                    });
                })
                .catch(function () { status.textContent = 'Could not recalculate. Click Calculate.'; });
        }

        costingForm.addEventListener('input', function () {
            clearTimeout(timer);
            timer = setTimeout(recalc, 300);
        });
    }

    /* ---------- 5. Job form: live amount / GST / total / profit ---------- */
    var preview = document.getElementById('jobPreview');
    if (preview) {
        var money = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        var get = function (id) { var el = document.getElementById(id); return el ? parseFloat(el.value) || 0 : 0; };
        var out = function (key, value) { preview.querySelector('[data-preview="' + key + '"]').textContent = '₹' + money.format(value); };

        var update = function () {
            var amount = get('id_price');
            var gst = amount * get('id_gst_percent') / 100;
            out('amount', amount);
            out('gst', gst);
            out('total', amount + gst);
            out('profit', amount - get('id_cost'));
        };
        ['id_quantity', 'id_price', 'id_gst_percent', 'id_cost'].forEach(function (id) {
            var el = document.getElementById(id);
            if (el) el.addEventListener('input', update);
        });
        update();

        // Price for all copies from the item's price list (slabs): first slab that covers the qty;
        // above the last slab, the last slab's per-copy rate; no list: sale rate x qty.
        var itemPick = document.getElementById('id_item'), priceBox = document.getElementById('id_price'),
            qtyBox = document.getElementById('id_quantity'), hint = document.getElementById('priceHint');
        var whole = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });
        var fillPrice = function () {
            if (!itemPick || !priceBox) return;
            var opt = itemPick.options[itemPick.selectedIndex], info = {};
            try { info = JSON.parse((opt && opt.dataset.fill) || '{}'); } catch (e) { info = {}; }
            var qty = parseInt(qtyBox && qtyBox.value, 10) || 0, slabs = (info.price_list || []).map(function (r) {
                return [parseInt(r[0], 10), parseFloat(r[1])];
            }).sort(function (a, b) { return a[0] - b[0]; });
            var price = null, note = '';
            var custRates = {}, custPick = document.getElementById('id_customer'),
                typePick = document.getElementById('id_product_type');
            try { custRates = JSON.parse((document.getElementById('customerRates') || {}).textContent || '{}'); } catch (e) { custRates = {}; }
            var cr = custPick && custRates[custPick.value], ptRate = cr && cr.method === 'existing' && typePick ? parseFloat(cr.rates[typePick.value]) : NaN;
            if (qty > 0 && !isNaN(ptRate)) {
                price = Math.round(ptRate * qty * 100) / 100;
                note = 'Customer rate ₹' + ptRate + ' x ' + whole.format(qty) + ' (Rate master)';
            } else if (qty > 0 && slabs.length) {
                for (var i = 0; i < slabs.length; i++) {
                    if (qty <= slabs[i][0]) { price = slabs[i][1]; note = 'Price list: up to ' + whole.format(slabs[i][0]) + ' copies'; break; }
                }
                if (price === null) {
                    var last = slabs[slabs.length - 1], extraQty = parseInt(info.extra_qty, 10),
                        extraPrice = parseFloat(info.extra_price);
                    if (extraQty > 0 && !isNaN(extraPrice)) {
                        var lots = Math.ceil((qty - last[0]) / extraQty);   // a part lot counts as a full lot
                        price = last[1] + lots * extraPrice;
                        note = whole.format(last[0]) + ' copies ₹' + whole.format(last[1]) + ' + ' + lots + ' x ₹' +
                               whole.format(extraPrice) + ' (every extra ' + whole.format(extraQty) + ')';
                    } else {
                        price = Math.round(last[1] * qty / last[0]);
                        note = 'Price list: above ' + whole.format(last[0]) + ' copies, same rate';
                    }
                }
            } else if (qty > 0 && parseFloat(info.sale_rate)) {
                price = Math.round(parseFloat(info.sale_rate) * qty * 100) / 100;
                note = 'Sale rate ₹' + info.sale_rate + ' x ' + whole.format(qty);
            }
            if (hint) hint.textContent = note;
            if (price !== null) {
                priceBox.value = price.toFixed(2);
                update();
            }
        };
        if (itemPick) itemPick.addEventListener('change', fillPrice);
        if (qtyBox) qtyBox.addEventListener('input', fillPrice);
        ['id_customer', 'id_product_type'].forEach(function (id) {
            var el = document.getElementById(id);
            if (el) el.addEventListener('change', fillPrice);
        });
    }

    /* ---------- Outsource work form: live amount / GST / total ---------- */
    var outPreview = document.getElementById('outPreview');
    if (outPreview) {
        var outMoney = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        var outVal = function (id) { var el = document.getElementById(id); return el ? parseFloat(el.value) || 0 : 0; };
        var outPut = function (key, v) { outPreview.querySelector('[data-out="' + key + '"]').textContent = '₹' + outMoney.format(v); };
        var outCalc = function () {
            var amount = outVal('id_qty') * outVal('id_rate');
            var gst = amount * outVal('id_gst_percent') / 100;
            outPut('amount', amount);
            outPut('gst', gst);
            outPut('total', amount + gst);
        };
        ['id_qty', 'id_rate', 'id_gst_percent'].forEach(function (id) {
            var el = document.getElementById(id);
            if (el) el.addEventListener('input', outCalc);
        });
        outCalc();
    }

    /* ---------- Field help: the help line under a box is hidden (CSS); show it as a tooltip on the label ---------- */
    document.querySelectorAll('small.help').forEach(function (help) {
        var box = help.closest('.field, .uf-field');
        var label = box && box.querySelector('label');
        var text = (help.textContent || '').trim();
        if (label && text && !label.title) { label.title = text; label.dataset.help = '1'; }
    });

    /* ---------- Hold remarks: picking "On hold" asks why before the Status dropdown saves itself ---------- */
    var holdAsk = document.getElementById('holdAsk');
    if (holdAsk && typeof holdAsk.showModal === 'function') {
        var holdText = document.getElementById('holdAskText');
        var holdError = document.getElementById('holdAskError');
        var holdPick = null, holdWas = '', holdSent = false;
        document.querySelectorAll('select[data-hold-ask]').forEach(function (pick) {
            pick.dataset.was = pick.value;
        });
        // Capture phase: runs before the autosubmit listeners, so the form is not sent without remarks
        document.addEventListener('change', function (e) {
            var pick = e.target;
            if (!pick.matches || !pick.matches('select[data-hold-ask]') || pick.value !== 'on_hold') return;
            e.stopPropagation();
            holdPick = pick; holdWas = pick.dataset.was || ''; holdSent = false;
            document.getElementById('holdAskTitle').textContent = 'Put ' + pick.dataset.holdAsk + ' on hold';
            holdText.value = '';
            holdError.hidden = true;
            holdAsk.showModal();
            holdText.focus();
        }, true);
        holdAsk.querySelector('[data-hold-cancel]').addEventListener('click', function () { holdAsk.close(); });
        holdAsk.addEventListener('close', function () {
            if (holdPick && !holdSent) holdPick.value = holdWas;      // cancelled: back to the old status
        });
        holdAsk.querySelector('form').addEventListener('submit', function (e) {
            e.preventDefault();
            var reason = holdText.value.trim();
            if (!reason) { holdError.hidden = false; holdText.focus(); return; }
            var form = holdPick && holdPick.form;
            if (!form) return;
            form.querySelector('input[name="hold_reason"]').value = reason;
            holdSent = true;
            holdAsk.close();
            if (form.requestSubmit) form.requestSubmit(); else form.submit();
        });
    }

    /* ---------- Department screens: a Status dropdown saves itself; machine timers tick ---------- */
    document.querySelectorAll('select[data-autosubmit]').forEach(function (pick) {
        pick.addEventListener('change', function () {
            if (!pick.form) return;
            pick.disabled = false;
            if (pick.form.requestSubmit) pick.form.requestSubmit(); else pick.form.submit();
        });
    });
    var timers = document.querySelectorAll('[data-timer][data-running]');
    if (timers.length) {
        var loaded = Date.now();
        var tick = function () {
            var gone = Math.floor((Date.now() - loaded) / 1000);
            timers.forEach(function (t) {
                var mins = Math.floor(((parseInt(t.dataset.timer, 10) || 0) + gone) / 60), h = Math.floor(mins / 60);
                t.textContent = '⏱ ' + (h ? h + ' h ' + (mins % 60) + ' m' : mins + ' m');
            });
        };
        setInterval(tick, 20000);
    }

    /* ---------- Fill-in dropdowns (forms/common.py FillSelect) ----------
       Picking an item on a job order, or a job order on a job card, copies its details
       (option data-fill = {"field name": value}) into the other boxes. Blank values keep what is typed. */
    document.querySelectorAll('select[data-fill-select]').forEach(function (pick) {
        pick.addEventListener('change', function () {
            var opt = pick.options[pick.selectedIndex], values;
            if (!opt || !opt.dataset.fill || !pick.form) return;
            try { values = JSON.parse(opt.dataset.fill); } catch (e) { return; }
            Object.keys(values).forEach(function (name) {
                var value = values[name], box = pick.form.elements[name];
                if (value === '' || value === null || !box) return;
                value = String(value);
                if (box.tagName) {   // one box: text, number, date or dropdown
                    box.value = value;
                    box.dispatchEvent(new Event(box.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
                } else {             // a row of tick options (radio buttons)
                    Array.prototype.forEach.call(box, function (r) {
                        if (r.value === value) { r.checked = true; r.dispatchEvent(new Event('change', { bubbles: true })); }
                    });
                }
            });
        });
    });

    /* ---------- Job card form: live waste % / output per hour ---------- */
    var cardPreview = document.getElementById('cardPreview');
    if (cardPreview) {
        var num = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
        var val = function (id) { var el = document.getElementById(id); return el ? parseFloat(el.value) || 0 : 0; };
        var put = function (key, text) { cardPreview.querySelector('[data-card="' + key + '"]').textContent = text; };
        var refresh = function () {
            var planned = val('id_planned_qty'), good = val('id_good_qty'), waste = val('id_waste_qty'), hours = val('id_hours');
            put('waste', (good + waste ? (waste * 100 / (good + waste)).toFixed(1) : '0.0') + '%');
            put('rate', hours ? num.format(good / hours) : '0');
            put('left', num.format(Math.max(planned - good, 0)));
        };
        ['id_planned_qty', 'id_good_qty', 'id_waste_qty', 'id_hours'].forEach(function (id) {
            var el = document.getElementById(id);
            if (el) el.addEventListener('input', refresh);
        });
        refresh();
    }

    /* ---------- Job card form: balance, contact no., tick boxes ---------- */
    var jobCardForm = document.getElementById('jobCardForm');
    if (jobCardForm) {
        var money = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        var balOut = document.getElementById('cardBalance');
        var total = document.getElementById('id_total_amount'), adv = document.getElementById('id_advance');
        var showBalance = function () {
            var b = (parseFloat(total.value) || 0) - (parseFloat(adv.value) || 0);
            balOut.textContent = '₹' + money.format(b);
        };
        if (balOut && total && adv) {
            total.addEventListener('input', showBalance);
            adv.addEventListener('input', showBalance);
            showBalance();
        }
        // Picking a customer fills "Contact no." (only when it is empty)
        var phonesEl = document.getElementById('customerPhones');
        var cust = document.getElementById('id_customer'), contact = document.getElementById('id_contact_no');
        if (phonesEl && cust && contact) {
            var phones = JSON.parse(phonesEl.textContent);
            cust.addEventListener('change', function () {
                if (!contact.value && phones[cust.value]) contact.value = phones[cust.value];
            });
        }
        // Tick boxes work like the paper: click a ticked one again to untick it
        jobCardForm.querySelectorAll('.field-radio input[type="radio"]').forEach(function (r) {
            if (r.name === 'order_type') return;   // the type always stays picked
            r.addEventListener('mousedown', function () { r.dataset.was = r.checked ? '1' : ''; });
            r.addEventListener('click', function () { if (r.dataset.was) { r.checked = false; r.dataset.was = ''; } });
        });
    }

    /* ---------- Linked dropdowns: Section > Category > Sub-category (item form) ----------
       A <select data-parent-select="id_section"> shows only options whose data-parent is the picked value.
       Options without data-parent (not yet placed under anything) always show. */
    document.querySelectorAll('select[data-parent-select]').forEach(function (child) {
        var parent = document.getElementById(child.dataset.parentSelect);
        if (!parent) return;
        function filter() {
            var pv = parent.value;
            Array.prototype.forEach.call(child.options, function (o) {
                var hide = !!(o.value && pv && o.dataset.parent && o.dataset.parent !== pv);
                o.hidden = hide; o.disabled = hide;
            });
            var cur = child.options[child.selectedIndex];
            if (cur && cur.disabled) { child.value = ''; child.dispatchEvent(new Event('change', { bubbles: true })); }
        }
        parent.addEventListener('change', filter);
        // Picking a child also sets the parent (e.g. pick "A4 / Copier paper" first -> section fills in).
        child.addEventListener('change', function () {
            var o = child.options[child.selectedIndex];
            if (o && o.value && o.dataset.parent && parent.value !== o.dataset.parent) {
                parent.value = o.dataset.parent;
                parent.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
        filter();
    });

    /* ---------- Item form: item name fills itself from size, brand, GSM, colour while it is empty ---------- */
    var itemName = document.getElementById('id_description');
    var itemGsm = document.getElementById('id_gsm');
    if (itemName && itemGsm) {
        var auto = !itemName.value.trim();
        var parts = ['id_size', 'id_brand', 'id_gsm', 'id_colour'].map(function (id) { return document.getElementById(id); });
        itemName.addEventListener('input', function () { auto = !itemName.value.trim(); });
        parts.forEach(function (inp) {
            if (!inp) return;
            inp.addEventListener('input', function () {
                if (!auto) return;
                itemName.value = parts.map(function (p) {
                    var v = p && p.value.trim();
                    return v && p.id === 'id_gsm' ? v + ' GSM' : v;
                }).filter(Boolean).join(' ');
            });
        });
    }

    /* ---------- Quick add: the "+" next to a dropdown adds a new name without leaving the form ---------- */
    var quickAdd = document.getElementById('quickAdd');
    if (quickAdd && typeof quickAdd.showModal === 'function') {
        var qaName = document.getElementById('quickAddName');
        var qaError = document.getElementById('quickAddError');
        var qaTitle = document.getElementById('quickAddTitle');
        var qaBtn = null;
        var csrf = document.querySelector('input[name="csrfmiddlewaretoken"]');
        document.querySelectorAll('[data-quick-add]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                qaBtn = btn;
                qaTitle.textContent = 'Add new ' + btn.dataset.label.toLowerCase();
                qaName.value = '';
                qaError.hidden = true;
                quickAdd.showModal();
                qaName.focus();
            });
        });
        quickAdd.querySelector('[data-quick-close]').addEventListener('click', function () { quickAdd.close(); });
        quickAdd.querySelector('form').addEventListener('submit', function (e) {
            e.preventDefault();
            var name = qaName.value.trim();
            if (!name || !qaBtn) { qaError.textContent = 'Type a name.'; qaError.hidden = false; return; }
            var body = new FormData();
            body.append('name', name);
            var parentSelect = qaBtn.dataset.parent ? document.getElementById(qaBtn.dataset.parent) : null;
            if (parentSelect) body.append('parent', parentSelect.value);
            fetch(qaBtn.dataset.quickAdd, {
                method: 'POST', body: body, credentials: 'same-origin',
                headers: { 'X-CSRFToken': csrf ? csrf.value : '', 'Accept': 'application/json' }
            }).then(function (r) { return r.json(); }).then(function (d) {
                if (!d.ok) { qaError.textContent = d.error || 'Could not add.'; qaError.hidden = false; return; }
                var select = document.getElementById(qaBtn.dataset.target);
                var opt = Array.prototype.find.call(select.options, function (o) { return o.value === String(d.id); });
                if (!opt) { opt = new Option(d.name, d.id); select.add(opt); }
                if (d.parent) { opt.dataset.parent = d.parent; opt.hidden = false; opt.disabled = false; }
                if (select.multiple) opt.selected = true;   // many values: add it to the ones already picked
                else select.value = String(d.id);
                select.dispatchEvent(new Event('change', { bubbles: true }));
                quickAdd.close();
            }).catch(function () { qaError.textContent = 'Could not add. Check the connection.'; qaError.hidden = false; });
        });
    }

    /* ---------- Lead form: secondary contacts / e-mails ("+ Add" moves the typed row into the list) ---------- */
    document.querySelectorAll('[data-multi]').forEach(function (box) {
        var prefix = box.dataset.multi;
        var total = document.getElementById('id_' + prefix + '-TOTAL_FORMS');
        var rows = box.querySelector('.multi-rows');
        var tpl = box.querySelector('template');
        var entries = box.querySelectorAll('[data-entry]');
        function add() {
            var values = {}, any = false;
            entries.forEach(function (inp) { values[inp.dataset.entry] = inp.value.trim(); if (values[inp.dataset.entry]) any = true; });
            if (!any) return false;
            var index = parseInt(total.value, 10) || 0;
            var wrap = document.createElement('div');
            wrap.innerHTML = tpl.innerHTML.replace(/__prefix__/g, String(index)).trim();
            var row = wrap.firstElementChild;
            Object.keys(values).forEach(function (key) {
                var inp = row.querySelector('[name="' + prefix + '-' + index + '-' + key + '"]');
                if (inp) inp.value = values[key];
            });
            rows.appendChild(row);
            total.value = index + 1;
            entries.forEach(function (inp) { inp.value = ''; });
            return true;
        }
        box.querySelector('[data-multi-add]').addEventListener('click', function () {
            if (!add()) entries[0].focus(); else entries[0].focus();
        });
        entries.forEach(function (inp) {
            inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); add(); entries[0].focus(); } });
        });
        rows.addEventListener('click', function (e) {
            var btn = e.target.closest('[data-multi-remove]');
            if (!btn) return;
            var row = btn.closest('.multi-row');
            var del = row.querySelector('input[name$="-DELETE"]');
            if (del) { del.checked = true; } else { row.querySelectorAll('input:not([type="hidden"])').forEach(function (i) { i.value = ''; }); }
            row.hidden = true;
        });
        // Typed in the top row but forgot "+ Add"? Save it anyway.
        var form = box.closest('form');
        if (form) form.addEventListener('submit', function () { add(); });
    });

    /* ---------- 7. Show / hide password (Create User page) ---------- */
    document.querySelectorAll('[data-toggle-password]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var input = document.getElementById(btn.dataset.togglePassword);
            if (!input) return;
            var show = input.type === 'password';
            input.type = show ? 'text' : 'password';
            btn.classList.toggle('on', show);
            btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
            btn.title = show ? 'Hide password' : 'Show password';
        });
    });

    // Grey "Select ..." placeholder text in empty dropdowns
    document.querySelectorAll('.uf-field select').forEach(function (sel) {
        var mark = function () { sel.classList.toggle('is-empty', !sel.value); };
        sel.addEventListener('change', mark);
        mark();
    });

    /* ---------- 9. Summary cards (every page): numbers count up from 0 ---------- */
    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var counters = document.querySelectorAll('.kpis .kpi-value, [data-countup]');
    if (counters.length && !reduceMotion) {
        counters.forEach(function (el, index) {
            var finalText = el.textContent.trim();          // the exact server figure
            var match = finalText.match(/^(₹?)(-?[\d,]+(?:\.(\d+))?)(%?)$/);
            if (!match) return;                             // "-" or text: leave as it is
            var prefix = match[1], suffix = match[4];
            var decimals = match[3] ? match[3].length : 0;
            var target = parseFloat(match[2].replace(/,/g, ''));
            if (!target) return;                            // 0: nothing to count
            var fmt = new Intl.NumberFormat('en-IN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
            var duration = 1400, delay = 250 + index * 80, start = null, written;
            function write(text) { written = text; el.textContent = text; }
            write(prefix + fmt.format(0) + suffix);
            function step(now) {
                if (el.textContent !== written) return;     // page updated it live (costing / status change): stop
                if (start === null) start = now;
                var t = Math.min((now - start) / duration, 1);
                var eased = 1 - Math.pow(1 - t, 4);         // fast, then gently slows down
                write(t < 1 ? prefix + fmt.format(target * eased) + suffix : finalText);
                if (t < 1) requestAnimationFrame(step);
            }
            setTimeout(function () { requestAnimationFrame(step); }, delay);
        });
    }

    /* ---------- 8. Job Orders list: change status in the row ---------- */
    document.querySelectorAll('.status-form').forEach(function (form) {
        var select = form.querySelector('.status-select');
        select.addEventListener('change', function () {
            var previous = select.dataset.current;
            select.disabled = true;
            var data = new FormData(form);
            data.set('status', select.value);
            fetch(form.action, { method: 'POST', body: data, headers: { 'Accept': 'application/json' } })
                .then(function (res) { return res.json().then(function (d) { if (!res.ok || !d.ok) throw d; return d; }); })
                .then(function (d) {
                    select.className = 'status-select st-' + d.status + ' saved';
                    select.dataset.current = d.status;
                    var row = form.closest('tr');
                    var bal = row && row.querySelector('[data-balance] strong');
                    if (bal) bal.textContent = d.balance;
                    if (d.cells && row) Object.keys(d.cells).forEach(function (key) {
                        var cell = row.querySelector('[data-cell="' + key + '"]');
                        if (!cell) return;
                        cell.textContent = d.cells[key].text;
                        if (d.cells[key].cls) cell.className = d.cells[key].cls;
                    });
                    Object.keys(d.kpis).forEach(function (key) {
                        var el = document.querySelector('[data-kpi="' + key + '"]');
                        if (el) el.textContent = d.kpis[key];
                    });
                    var dot = document.querySelector('.dot-count');
                    if (dot && d.kpis.quotes_waiting !== undefined) { dot.textContent = d.kpis.quotes_waiting; dot.hidden = d.kpis.quotes_waiting === '0'; }
                    if (d.message) {  // e.g. "Apna Bazaar added to your customer list."
                        var panel = form.closest('section') || document.querySelector('main');
                        var note = document.createElement('div');
                        note.className = 'msg msg-success';
                        note.textContent = d.message;
                        if (panel && panel.parentNode) panel.parentNode.insertBefore(note, panel);
                        setTimeout(function () { note.remove(); }, 6000);
                    }
                    setTimeout(function () { select.classList.remove('saved'); }, 1200);
                })
                .catch(function (d) {
                    select.value = previous;  // put it back
                    if (d && d.error) window.alert(d.error);
                    select.classList.add('failed');
                    setTimeout(function () { select.classList.remove('failed'); }, 1500);
                })
                .then(function () { select.disabled = false; });
        });
    });

    /* ---------- 6. Copy quote line ---------- */
    var copyBtn = document.getElementById('copyQuote');
    if (copyBtn) {
        copyBtn.addEventListener('click', function () {
            var text = document.getElementById('quoteLine').textContent.trim();
            navigator.clipboard.writeText(text).then(function () {
                copyBtn.textContent = 'Copied ✓';
                setTimeout(function () { copyBtn.textContent = 'Copy quote line'; }, 1500);
            });
        });
    }
    /* ---------- 9. Purchases: "Paid in full" in the row ---------- */
    document.querySelectorAll('.pay-form').forEach(function (form) {
        form.addEventListener('submit', function (e) {
            e.preventDefault();
            var btn = form.querySelector('button');
            btn.disabled = true;
            fetch(form.action, { method: 'POST', body: new FormData(form), headers: { 'Accept': 'application/json' } })
                .then(function (res) { return res.json().then(function (d) { if (!res.ok || !d.ok) throw d; return d; }); })
                .then(function (d) {
                    var row = form.closest('tr');
                    Object.keys(d.cells).forEach(function (key) {
                        var cell = row.querySelector('[data-cell="' + key + '"]');
                        if (!cell) return;
                        cell.textContent = d.cells[key].text;
                        if (d.cells[key].cls) cell.className = d.cells[key].cls;
                    });
                    Object.keys(d.kpis).forEach(function (key) {
                        var el = document.querySelector('[data-kpi="' + key + '"]');
                        if (el) el.textContent = d.kpis[key];
                    });
                    row.classList.remove('row-pay-now');
                    form.remove();
                })
                .catch(function () { form.submit(); });  // fall back to a normal post
        });
    });

    /* ---------- 10. Purchase bill form: amount, bill total and balance while typing ---------- */
    var billForm = document.getElementById('billForm');
    if (billForm) {
        var num = function (name) { var el = billForm.querySelector('[name="' + name + '"]'); return el ? parseFloat(el.value) || 0 : 0; };
        var inr = function (v) { return '₹' + Math.round(v).toLocaleString('en-IN'); };
        var days = JSON.parse(document.getElementById('creditDays').textContent);
        var updateBill = function () {
            var amount = num('qty') * num('rate');
            var total = amount * (1 + num('gst_percent') / 100);
            document.getElementById('sumAmount').textContent = inr(amount);
            document.getElementById('sumTotal').textContent = inr(total);
            document.getElementById('sumBalance').textContent = inr(total - num('paid'));
            var supplier = billForm.querySelector('[name="supplier"]').value;
            var date = billForm.querySelector('[name="date"]').value;
            var payBy = document.getElementById('sumPayBy');
            if (supplier && date && days[supplier] !== undefined) {
                var d = new Date(date + 'T00:00:00');
                d.setDate(d.getDate() + days[supplier]);
                payBy.textContent = d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).replace(/ /g, '-');
            } else { payBy.textContent = '-'; }
        };
        // Picking an item fills its unit, purchase rate and GST % from the Item master
        var itemInfoEl = document.getElementById('itemInfo');
        var itemInfo = itemInfoEl ? JSON.parse(itemInfoEl.textContent) : {};
        var itemSel = billForm.querySelector('[name="item"]');
        if (itemSel) itemSel.addEventListener('change', function () {
            var info = itemInfo[itemSel.value];
            if (!info) return;
            billForm.querySelector('[name="unit"]').value = info.unit;
            if (parseFloat(info.rate)) billForm.querySelector('[name="rate"]').value = info.rate;
            billForm.querySelector('[name="gst_percent"]').value = info.gst;
        });
        billForm.addEventListener('input', updateBill);
        billForm.addEventListener('change', updateBill);
        var fullBtn = document.getElementById('paidInFull');
        if (fullBtn) fullBtn.addEventListener('click', function () {
            var total = num('qty') * num('rate') * (1 + num('gst_percent') / 100);
            billForm.querySelector('[name="paid"]').value = total.toFixed(2);
            updateBill();
        });
        updateBill();
    }

    /* ---------- Purchase order form: item fills UOM and rate; amount = qty x rate ---------- */
    var poForm = document.getElementById('poForm');
    if (poForm) {
        var poNum = function (name) { var el = poForm.querySelector('[name="' + name + '"]'); return el ? parseFloat(el.value) || 0 : 0; };
        var poInfoEl = document.getElementById('itemInfo');
        var poInfo = poInfoEl ? JSON.parse(poInfoEl.textContent) : {};
        var poAmount = function () {
            document.getElementById('poAmount').textContent = '₹' + Math.round(poNum('qty') * poNum('rate')).toLocaleString('en-IN');
        };
        var poItem = poForm.querySelector('[name="item"]');
        if (poItem) poItem.addEventListener('change', function () {
            var info = poInfo[poItem.value];
            if (!info) return;
            poForm.querySelector('[name="unit"]').value = info.unit;
            if (parseFloat(info.rate)) poForm.querySelector('[name="rate"]').value = info.rate;
            poAmount();
        });
        poForm.addEventListener('input', poAmount);
        poAmount();
    }

    /* ---------- Consuming entry form: show the stock left of the picked consumable ---------- */
    var consumeForm = document.getElementById('consumeForm');
    if (consumeForm) {
        var leftData = JSON.parse(document.getElementById('stockLeftData').textContent);
        var leftItem = consumeForm.querySelector('[name="item"]');
        var showLeft = function () {
            document.getElementById('stockLeft').textContent = leftData[leftItem.value] ? 'Stock now: ' + leftData[leftItem.value] : '';
        };
        leftItem.addEventListener('change', showLeft);
        showLeft();
    }

    /* ---------- Department Rights screen: module sidebar + permission matrix ---------- */
    document.querySelectorAll('[data-autosubmit]').forEach(function (sel) {
        sel.addEventListener('change', function () { sel.form.submit(); });
    });
    var rightsForm = document.getElementById('rightsForm');
    if (rightsForm) {
        var list = function (scope, sel) { return Array.prototype.slice.call(scope.querySelectorAll(sel)); };
        var acts = function (scope) { return list(scope, 'input[data-act]'); };
        var onCount = function (items) { return items.filter(function (c) { return c.checked; }).length; };
        var mark = function (box, items) {
            var on = onCount(items);
            box.checked = items.length > 0 && on === items.length;
            box.indeterminate = on > 0 && on < items.length;
        };
        var panels = list(rightsForm, '[data-mod]');
        var refresh = function (panel) {
            var key = panel.dataset.mod;
            var all = acts(panel);
            var on = onCount(all);
            rightsForm.querySelector('[data-mod-on="' + key + '"]').textContent = on;
            rightsForm.querySelector('[data-mod-bar="' + key + '"]').style.width = (all.length ? on * 100 / all.length : 0) + '%';
            list(panel, '[data-col]').forEach(function (b) { mark(b, list(panel, 'input[data-act="' + b.dataset.col + '"]')); });
            list(panel, '[data-group]').forEach(function (g) { mark(g.querySelector('[data-group-all]'), acts(g)); });
            list(panel, '[data-page]').forEach(function (row) { mark(row.querySelector('[data-page-all]'), acts(row)); });
            var every = acts(rightsForm);
            var total = onCount(every);
            var pct = every.length ? Math.round(total * 100 / every.length) : 0;
            rightsForm.querySelector('[data-total-on]').textContent = total;
            rightsForm.querySelector('[data-total-pct]').textContent = pct + '%';
            rightsForm.querySelector('[data-total-ring]').style.setProperty('--p', pct);
        };
        var set = function (items, value) { items.forEach(function (c) { c.checked = value; }); };
        panels.forEach(function (panel) {
            panel.addEventListener('change', function (e) {
                var t = e.target;
                if (t.matches('[data-col]')) set(list(panel, 'input[data-act="' + t.dataset.col + '"]'), t.checked);
                else if (t.matches('[data-group-all]')) set(acts(t.closest('[data-group]')), t.checked);
                else if (t.matches('[data-page-all]')) set(acts(t.closest('[data-page]')), t.checked);
                refresh(panel);
            });
            refresh(panel);
        });
        var current = function () { return panels.filter(function (p) { return !p.hidden; })[0]; };
        var tabInput = rightsForm.querySelector('[data-rx-tab]');
        list(rightsForm, '[data-mod-tab]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                panels.forEach(function (p) { p.hidden = p.dataset.mod !== btn.dataset.modTab; });
                list(rightsForm, '[data-mod-tab]').forEach(function (b) { b.classList.toggle('on', b === btn); });
                tabInput.value = btn.dataset.modTab;
                var filterTab = document.querySelector('#rightsFilter [name="tab"]');
                if (filterTab) filterTab.value = btn.dataset.modTab;
                search();
            });
        });
        list(rightsForm, '[data-preset]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var panel = current();
                acts(panel).forEach(function (c) {
                    c.checked = btn.dataset.preset === 'all' || (btn.dataset.preset === 'view' && c.dataset.act === 'view');
                });
                refresh(panel);
            });
        });
        var searchBox = rightsForm.querySelector('[data-rx-search]');
        var search = function () {
            var q = (searchBox.value || '').trim().toLowerCase();
            panels.forEach(function (panel) {
                var shown = 0;
                list(panel, '[data-group]').forEach(function (g) {
                    var rows = list(g, '[data-page]');
                    var visible = 0;
                    rows.forEach(function (row) {
                        var match = !q || row.dataset.name.indexOf(q) !== -1;
                        row.hidden = !match;
                        if (match) visible++;
                    });
                    g.hidden = visible === 0;
                    shown += visible;
                });
                panel.querySelector('.rx-empty').hidden = shown > 0;
            });
        };
        searchBox.addEventListener('input', search);
        searchBox.addEventListener('keydown', function (e) { if (e.key === 'Enter') e.preventDefault(); });
    }

    /* ---------- Searchable dropdowns: every form dropdown gets a search box ----------
       The real <select> stays in the form (hidden) and keeps all its events, so fill-ins, linked
       dropdowns and the "+" quick add work as before. Skip one with data-no-search. */
    var ssOpen = null;
    var ssClose = function () { if (ssOpen) ssOpen.close(); };
    document.addEventListener('mousedown', function (e) {
        if (ssOpen && !ssOpen.wrap.contains(e.target) && !ssOpen.panel.contains(e.target)) ssClose();
    });
    window.addEventListener('resize', ssClose);
    window.addEventListener('scroll', function (e) {   // the page scrolled (not the list, not the hidden select)
        if (ssOpen && !ssOpen.panel.contains(e.target) && !ssOpen.wrap.contains(e.target)) ssClose();
    }, true);

    var makeSearchable = function (select) {
        if (select.dataset.ssDone) return;
        select.dataset.ssDone = '1';
        var wrap = document.createElement('div');
        wrap.className = 'ss';
        select.parentNode.insertBefore(wrap, select);
        wrap.appendChild(select);
        select.classList.add('ss-native');
        select.tabIndex = -1;
        select.setAttribute('aria-hidden', 'true');

        // Many values (e.g. Item: Finishing): the picked ones show as chips inside the field, x removes one
        var multi = select.multiple;
        var btn = document.createElement(multi ? 'div' : 'button');
        if (multi) {
            btn.tabIndex = 0;
            btn.setAttribute('role', 'combobox');
            wrap.classList.add('ss-multi');
        } else {
            btn.type = 'button';
        }
        btn.className = 'ss-trigger';
        btn.setAttribute('aria-haspopup', 'listbox');
        btn.setAttribute('aria-expanded', 'false');
        var text = document.createElement('span');
        text.className = 'ss-text';
        btn.appendChild(text);
        wrap.appendChild(btn);
        if (select.id) {
            document.querySelectorAll('label[for="' + select.id + '"]').forEach(function (label) {
                label.addEventListener('click', function (e) { e.preventDefault(); btn.focus(); });
            });
        }

        var panel = document.createElement('div');
        panel.className = 'ss-panel';
        panel.hidden = true;
        var search = document.createElement('input');
        search.type = 'search';
        search.className = 'ss-search';
        search.placeholder = 'Type to search ...';
        search.autocomplete = 'off';
        search.setAttribute('aria-label', 'Search');
        var list = document.createElement('ul');
        list.className = 'ss-list';
        list.setAttribute('role', 'listbox');
        panel.appendChild(search);
        panel.appendChild(list);
        document.body.appendChild(panel);

        var fireChange = function () { select.dispatchEvent(new Event('change', { bubbles: true })); };
        var refresh = function () {
            if (multi) {
                text.innerHTML = '';
                var picked = Array.prototype.filter.call(select.options, function (o) { return o.selected && o.value; });
                if (!picked.length) text.textContent = select.dataset.placeholder || 'Select ...';
                picked.forEach(function (o) {
                    var chip = document.createElement('span');
                    chip.className = 'ss-chip';
                    chip.textContent = o.text;
                    var x = document.createElement('span');
                    x.className = 'ss-x';
                    x.textContent = '×';
                    x.title = 'Remove ' + o.text;
                    x.setAttribute('role', 'button');
                    x.addEventListener('mousedown', function (e) { e.preventDefault(); e.stopPropagation(); });
                    x.addEventListener('click', function (e) {
                        e.stopPropagation();
                        o.selected = false;
                        refresh();
                        if (ssOpen === api) render();
                        fireChange();
                    });
                    chip.appendChild(x);
                    text.appendChild(chip);
                });
                btn.classList.toggle('ss-empty', !picked.length);
                btn.setAttribute('aria-disabled', select.disabled ? 'true' : 'false');
                return;
            }
            var o = select.options[select.selectedIndex];
            text.textContent = o ? o.text : '';
            btn.classList.toggle('ss-empty', !o || !o.value);
            btn.disabled = select.disabled;
        };
        var items = [], active = -1;
        var setActive = function (n) {
            if (items[active]) items[active].classList.remove('ss-act');
            active = Math.min(Math.max(n, 0), items.length - 1);
            if (items[active]) {
                items[active].classList.add('ss-act');
                items[active].scrollIntoView({ block: 'nearest' });
            }
        };
        var api = {
            wrap: wrap, panel: panel,
            close: function () {
                panel.hidden = true;
                btn.setAttribute('aria-expanded', 'false');
                wrap.classList.remove('ss-on');
                if (ssOpen === api) ssOpen = null;
            }
        };
        var pick = function (i) {
            if (multi) {   // tick / untick and keep the list open for the next one
                var keep = active;
                select.options[i].selected = !select.options[i].selected;
                refresh();
                render();
                setActive(keep);
                search.focus();
                fireChange();
                return;
            }
            var changed = select.selectedIndex !== i;
            select.selectedIndex = i;
            api.close();
            btn.focus();
            refresh();
            if (changed) select.dispatchEvent(new Event('change', { bubbles: true }));
        };
        var render = function () {
            var q = search.value.trim().toLowerCase();
            var chosen = 0;
            list.innerHTML = '';
            items = [];
            active = -1;
            Array.prototype.forEach.call(select.options, function (o, i) {
                if (o.hidden || o.disabled) return;   // e.g. categories of another section
                if (multi && !o.value) return;
                if (q && o.text.toLowerCase().indexOf(q) === -1) return;
                var li = document.createElement('li');
                li.className = 'ss-opt' + (o.value ? '' : ' ss-blank') + (multi ? ' ss-tick' : '');
                li.setAttribute('role', 'option');
                li.textContent = o.text;
                li.dataset.index = i;
                if (multi ? o.selected : i === select.selectedIndex) {
                    li.classList.add('ss-sel');
                    li.setAttribute('aria-selected', 'true');
                    if (!multi) chosen = items.length;
                }
                li.addEventListener('mousedown', function (e) { e.preventDefault(); e.stopPropagation(); pick(i); });
                list.appendChild(li);
                items.push(li);
            });
            if (!items.length) {
                var none = document.createElement('li');
                none.className = 'ss-none';
                none.textContent = 'No match';
                list.appendChild(none);
            }
            setActive(q ? 0 : chosen);
        };
        var place = function () {
            // straight under the box, same width (worked out in screen px, then turned into CSS px for the zoom)
            var r = btn.getBoundingClientRect(), z = zoomOf(btn);
            var w = Math.max(r.width, 220 * z);
            panel.style.width = w / z + 'px';
            panel.style.left = Math.max(8, Math.min(r.left, window.innerWidth - w - 8)) / z + 'px';
            var h = Math.min(panel.offsetHeight, 330) * z, below = window.innerHeight - r.bottom;
            panel.style.top = (below < h + 12 && r.top > below ? Math.max(8, r.top - h - 4) : r.bottom + 4) / z + 'px';
        };
        var open = function (typed) {
            if (select.disabled) return;
            ssClose();
            search.value = typed || '';
            panel.hidden = false;
            render();
            btn.setAttribute('aria-expanded', 'true');
            wrap.classList.add('ss-on');
            place();
            ssOpen = api;
            search.focus();
        };
        if (multi) list.setAttribute('aria-multiselectable', 'true');
        btn.addEventListener('click', function () { if (ssOpen === api) api.close(); else open(); });
        btn.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); }
            else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); open(e.key); }
        });
        search.addEventListener('input', render);
        search.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown') { e.preventDefault(); setActive(active + 1); }
            else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(active - 1); }
            else if (e.key === 'Enter') { e.preventDefault(); if (items[active]) pick(+items[active].dataset.index); }
            else if (e.key === 'Escape') { e.preventDefault(); api.close(); btn.focus(); }
            else if (e.key === 'Tab') { api.close(); }
        });
        select.addEventListener('change', refresh);   // fill-ins, linked dropdowns, quick add
        select.addEventListener('ss-refresh', refresh);
        new MutationObserver(refresh).observe(select, { childList: true, subtree: true, attributes: true,
                                                         attributeFilter: ['disabled', 'selected', 'hidden'] });
        refresh();
    };
    document.querySelectorAll('.field select, .uf-field select:not([multiple]), .filters select:not([multiple])').forEach(function (s) {
        if (s.classList.contains('status-select') || s.hasAttribute('data-per-page') || s.hasAttribute('data-no-search')) return;
        makeSearchable(s);
    });
    window.addEventListener('pageshow', function () {   // back button: the browser may have restored a value
        document.querySelectorAll('select.ss-native').forEach(function (s) { s.dispatchEvent(new Event('ss-refresh')); });
    });

    /* ---------- Copy buttons ([data-copy="text"]) ---------- */
    document.querySelectorAll('[data-copy]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var label = btn.querySelector('span');
            var done = function () {
                btn.classList.add('copied');
                if (label) { var was = label.textContent; label.textContent = 'Copied'; setTimeout(function () { label.textContent = was; btn.classList.remove('copied'); }, 1500); }
            };
            if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(btn.dataset.copy).then(done, function () {});
            else { var box = document.createElement('textarea'); box.value = btn.dataset.copy; document.body.appendChild(box); box.select();
                   try { document.execCommand('copy'); done(); } catch (e) { /* no clipboard */ } box.remove(); }
        });
    });

    /* ---------- Gentle 3D tilt that follows the mouse ([data-tilt], e.g. the customer visiting card) ---------- */
    if (!reduceMotion) {
        document.querySelectorAll('[data-tilt]').forEach(function (card) {
            card.addEventListener('mousemove', function (e) {
                var r = card.getBoundingClientRect();
                var x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
                card.style.transform = 'perspective(900px) rotateY(' + (x * 6).toFixed(2) + 'deg) rotateX(' + (-y * 6).toFixed(2) + 'deg)';
            });
            card.addEventListener('mouseleave', function () { card.style.transform = ''; });
        });
    }

    /* ---------- Tabs ([data-tabs] buttons with data-tab, panels with data-tab-panel; sliding ink; #tab in the URL) ---------- */
    document.querySelectorAll('[data-tabs]').forEach(function (bar) {
        var buttons = bar.querySelectorAll('[data-tab]');
        var ink = bar.querySelector('.cp-tab-ink');
        var scope = bar.parentNode;
        var show = function (name, push) {
            var found = false;
            buttons.forEach(function (b) {
                var on = b.dataset.tab === name;
                found = found || on;
                b.setAttribute('aria-selected', on ? 'true' : 'false');
                if (on && ink) { ink.style.left = b.offsetLeft + 'px'; ink.style.width = b.offsetWidth + 'px'; }
            });
            if (!found) return false;
            scope.querySelectorAll('[data-tab-panel]').forEach(function (p) { p.hidden = p.dataset.tabPanel !== name; });
            if (push) { try { history.replaceState(null, '', '#' + name); } catch (e) { /* file:// */ } }
            return true;
        };
        buttons.forEach(function (b) { b.addEventListener('click', function () { show(b.dataset.tab, true); }); });
        if (!show(location.hash.slice(1), false)) show(buttons[0].dataset.tab, false);
        window.addEventListener('resize', function () {
            var on = bar.querySelector('[aria-selected="true"]');
            if (on && ink) { ink.style.left = on.offsetLeft + 'px'; ink.style.width = on.offsetWidth + 'px'; }
        });
    });

    /* ---------- Departments: Sections pop-up (add, rename, delete) - templates/erp/master/department_list.html ---------- */
    var secDialog = document.getElementById('secDialog');
    var secJson = document.getElementById('sectionsData');
    if (secDialog && secJson && typeof secDialog.showModal === 'function') {
        var secData = JSON.parse(secJson.textContent);
        var secRows = secDialog.querySelector('[data-sec-rows]');
        var secForm = secDialog.querySelector('[data-sec-form]');
        var secInput = secForm.querySelector('input[name="name"]');
        var secError = secDialog.querySelector('[data-sec-error]');
        var secToken = secForm.querySelector('input[name="csrfmiddlewaretoken"]').value;
        var secDept = null;
        var url = function (kind, id) { return secDialog.dataset[kind + 'Url'].replace('/0/', '/' + id + '/'); };
        var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
        var who = function (p) { return p ? '<span class="who"><span class="who-ini">' + esc(p.initials) + '</span>' + esc(p.name) + '</span>' : '—'; };
        var showError = function (text) { secError.textContent = text || ''; secError.hidden = !text; };
        var post = function (to, fields) {
            var body = new FormData();
            Object.keys(fields || {}).forEach(function (k) { body.append(k, fields[k]); });
            return fetch(to, { method: 'POST', body: body, credentials: 'same-origin',
                               headers: { 'X-CSRFToken': secToken, 'Accept': 'application/json' } })
                .then(function (r) { return r.json().then(function (d) { if (!r.ok || !d.ok) throw d; return d; }); });
        };
        var counts = function () {   // the row's badge and the KPI tiles
            var list = secData[secDept].sections;
            var badge = document.querySelector('[data-sec-count="' + secDept + '"]');
            if (badge) badge.textContent = list.length + ' section' + (list.length === 1 ? '' : 's');
            var all = 0, empty = 0;
            Object.keys(secData).forEach(function (k) { all += secData[k].sections.length; if (!secData[k].sections.length) empty++; });
            var tile = document.querySelector('[data-dkpi="sections"]');
            if (tile && Object.keys(secData).length === +document.querySelector('[data-dkpi="departments"]').textContent) {
                tile.textContent = all;
                document.querySelector('[data-dkpi="empty"]').textContent = empty;
            }
        };
        var draw = function () {
            var list = secData[secDept].sections;
            secRows.innerHTML = list.length ? list.map(function (s) {
                return '<tr data-id="' + s.id + '"><td>' + s.id + '</td><td class="sec-name"><strong>' + esc(s.name) + '</strong></td>' +
                    '<td class="nowrap">' + esc(s.created_at || '—') + '</td><td>' + who(s.created_by) + '</td>' +
                    '<td class="nowrap">' + esc(s.updated_at || '—') + '</td><td>' + who(s.updated_by) + '</td>' +
                    '<td class="nowrap"><button type="button" class="link-btn" data-sec-edit>Rename</button>' +
                    '<button type="button" class="link-btn danger-text" data-sec-del>Delete</button></td></tr>';
            }).join('') : '<tr><td colspan="7" class="empty">No sections yet. Click "+ Add Section".</td></tr>';
        };
        var openAdd = function () { secForm.hidden = false; secInput.value = ''; showError(''); secInput.focus(); };
        var openDept = function (id, addNow) {
            secDept = id;
            secDialog.querySelector('#secTitle').textContent = secData[id].name + ' — Sections';
            secForm.hidden = true;
            showError('');
            draw();
            secDialog.showModal();
            if (addNow) openAdd();
        };
        document.querySelectorAll('[data-sections]').forEach(function (btn) {
            btn.addEventListener('click', function () { openDept(btn.dataset.sections, btn.hasAttribute('data-add-now')); });
        });
        secDialog.querySelector('[data-sec-close]').addEventListener('click', function () { secDialog.close(); });
        secDialog.addEventListener('click', function (e) { if (e.target === secDialog) secDialog.close(); });   // click outside
        secDialog.querySelector('[data-sec-add]').addEventListener('click', openAdd);
        secDialog.querySelector('[data-sec-cancel]').addEventListener('click', function () { secForm.hidden = true; showError(''); });
        secForm.addEventListener('submit', function (e) {
            e.preventDefault();
            var name = secInput.value.trim();
            if (!name) { showError('Type the section name.'); return; }
            post(url('add', secDept), { name: name }).then(function (d) {
                secData[secDept].sections.push(d.section);
                draw();
                counts();
                secInput.value = '';
                showError('');
                secInput.focus();   // ready for the next one
            }).catch(function (d) { showError((d && d.error) || 'Could not add. Check the connection.'); });
        });
        secRows.addEventListener('click', function (e) {
            var row = e.target.closest('tr[data-id]');
            if (!row) return;
            var id = +row.dataset.id;
            var list = secData[secDept].sections;
            var item = list.filter(function (s) { return s.id === id; })[0];
            if (e.target.closest('[data-sec-edit]')) {   // rename in the row
                var cell = row.querySelector('.sec-name');
                cell.innerHTML = '<span class="sec-rename"><input type="text" maxlength="80" aria-label="Section name"><button type="button" class="btn btn-accent btn-sm" data-ok>Save</button><button type="button" class="btn btn-ghost btn-sm" data-no>Cancel</button></span>';
                var box = cell.querySelector('input');
                box.value = item.name;
                box.focus();
                box.select();
                var save = function () {
                    post(url('edit', id), { name: box.value.trim() }).then(function (d) {
                        list[list.indexOf(item)] = d.section;
                        draw();
                        showError('');
                    }).catch(function (d) { showError((d && d.error) || 'Could not save.'); });
                };
                cell.querySelector('[data-ok]').addEventListener('click', save);
                cell.querySelector('[data-no]').addEventListener('click', draw);
                box.addEventListener('keydown', function (k) {
                    if (k.key === 'Enter') { k.preventDefault(); save(); }
                    else if (k.key === 'Escape') { k.preventDefault(); k.stopPropagation(); draw(); }
                });
            } else if (e.target.closest('[data-sec-del]')) {
                if (!window.confirm('Delete the section "' + item.name + '"?')) return;
                post(url('delete', id)).then(function () {
                    list.splice(list.indexOf(item), 1);
                    draw();
                    counts();
                }).catch(function (d) { showError((d && d.error) || 'Could not delete.'); });
            }
        });
    }

    /* ---------- Filter bars: search as you type, dropdowns apply at once (no need to click Filter) ---------- */
    var REFOCUS = 'erp-filter-focus';
    document.querySelectorAll('form.filters').forEach(function (form) {
        if (form.method.toLowerCase() !== 'get') return;
        var here = new URLSearchParams(location.search);
        if (here.get('per_page') && !form.elements.per_page) {   // keep "View N rows"
            var keep = document.createElement('input');
            keep.type = 'hidden';
            keep.name = 'per_page';
            keep.value = here.get('per_page');
            form.appendChild(keep);
        }
        var send = function (box) {
            try { sessionStorage.setItem(REFOCUS, box ? box.name : ''); } catch (e) { /* private window */ }
            form.submit();
        };
        form.querySelectorAll('input[type="search"], input[type="text"]').forEach(function (box) {
            var timer, last = box.value;
            box.addEventListener('input', function () {
                clearTimeout(timer);
                timer = setTimeout(function () {
                    if (box.value.trim() === last.trim()) return;
                    send(box);
                }, 600);
            });
            box.addEventListener('keydown', function (e) { if (e.key === 'Enter') clearTimeout(timer); });
        });
        form.querySelectorAll('select, input[type="date"]').forEach(function (el) {
            el.addEventListener('change', function () { send(null); });
        });
        // After the page reloads, put the cursor back at the end of the search box
        var name = null;
        try { name = sessionStorage.getItem(REFOCUS); sessionStorage.removeItem(REFOCUS); } catch (e) { /* ignore */ }
        var again = name && form.elements[name];
        if (again && again.focus) {
            again.focus();
            var end = again.value.length;
            try { again.setSelectionRange(end, end); } catch (e) { /* type=search in old browsers */ }
        }
    });

    /* ---------- List footer: View N rows, Columns, Export (partials/pagination.html) ---------- */
    var clean = function (text) { return (text || '').replace(/\s+/g, ' ').trim(); };
    var cellText = function (cell) {
        var sel = cell.querySelector('select');   // a status dropdown: its chosen label
        if (sel) return sel.selectedIndex >= 0 ? clean(sel.options[sel.selectedIndex].text) : '';
        return clean(cell.textContent);
    };
    var store = {
        get: function (key) { try { return JSON.parse(localStorage.getItem(key)) || []; } catch (e) { return []; } },
        set: function (key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* private window */ } }
    };
    var openPop = null;
    var closePop = function () {
        if (!openPop) return;
        openPop.pop.hidden = true;
        openPop.btn.setAttribute('aria-expanded', 'false');
        openPop = null;
    };
    document.addEventListener('click', function (e) {
        if (openPop && !openPop.pop.contains(e.target) && !openPop.btn.contains(e.target)) closePop();
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closePop(); });
    window.addEventListener('resize', closePop);
    window.addEventListener('scroll', closePop, true);

    document.querySelectorAll('[data-list-foot]').forEach(function (foot) {
        var perPage = foot.querySelector('[data-per-page]');
        if (perPage) perPage.addEventListener('change', function () { perPage.form.submit(); });

        var wrap = foot.previousElementSibling;
        var table = wrap && (wrap.tagName === 'TABLE' ? wrap : wrap.querySelector('table'));
        if (!table || !table.tHead || !table.tHead.rows.length) return;
        var tools = foot.querySelector('[data-list-tools]');
        tools.hidden = false;

        var labels = Array.prototype.map.call(table.tHead.rows[0].cells, function (th) { return clean(th.textContent); });
        var numeric = Array.prototype.map.call(table.tHead.rows[0].cells, function (th) { return th.classList.contains('num'); });
        var key = 'erp-cols:' + location.pathname;
        var hidden = store.get(key).filter(function (l) { return labels.indexOf(l) !== -1; });

        // Columns: hide / show, remembered for this list
        var applyCols = function () {
            Array.prototype.forEach.call(table.rows, function (row) {
                if (row.cells.length !== labels.length) return;   // "No rows" line spans all columns
                Array.prototype.forEach.call(row.cells, function (cell, i) {
                    cell.classList.toggle('col-off', labels[i] !== '' && hidden.indexOf(labels[i]) !== -1);
                });
            });
        };
        var colsPop = foot.querySelector('[data-cols-pop]');
        labels.forEach(function (label) {
            if (!label) return;   // the Edit / action column
            var row = document.createElement('label');
            var box = document.createElement('input');
            box.type = 'checkbox';
            box.checked = hidden.indexOf(label) === -1;
            box.addEventListener('change', function () {
                hidden = hidden.filter(function (l) { return l !== label; });
                if (!box.checked) hidden.push(label);
                store.set(key, hidden);
                applyCols();
            });
            row.appendChild(box);
            row.appendChild(document.createTextNode(' ' + label));
            colsPop.appendChild(row);
        });
        var reset = document.createElement('button');
        reset.type = 'button';
        reset.className = 'lf-reset';
        reset.textContent = 'Show all columns';
        reset.addEventListener('click', function () {
            hidden = [];
            store.set(key, hidden);
            colsPop.querySelectorAll('input').forEach(function (b) { b.checked = true; });
            applyCols();
        });
        colsPop.appendChild(reset);
        applyCols();

        // Pop-up menus sit above the button (fixed, so the panel does not cut them off)
        foot.querySelectorAll('[data-pop-btn]').forEach(function (btn) {
            var pop = btn.nextElementSibling;
            btn.addEventListener('click', function () {
                if (openPop && openPop.pop === pop) { closePop(); return; }
                closePop();
                pop.hidden = false;
                btn.setAttribute('aria-expanded', 'true');
                var r = btn.getBoundingClientRect(), z = zoomOf(btn);
                var h = pop.offsetHeight * z, w = pop.offsetWidth * z;
                var top = r.top - h - 6 < 8 ? r.bottom + 6 : r.top - h - 6;
                pop.style.top = Math.max(8, top) / z + 'px';
                pop.style.left = Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8)) / z + 'px';
                openPop = { pop: pop, btn: btn };
            });
        });

        // Export: every row of this search (fetched with per_page=all), only the columns shown
        var grab = function (tbl) {
            var cols = [];
            labels.forEach(function (label, i) { if (label && hidden.indexOf(label) === -1) cols.push(i); });
            var rows = [];
            Array.prototype.forEach.call(tbl.tBodies[0] ? tbl.tBodies[0].rows : [], function (row) {
                if (row.cells.length !== labels.length) return;
                rows.push(cols.map(function (i) { return cellText(row.cells[i]); }));
            });
            return { head: cols.map(function (i) { return labels[i]; }), num: cols.map(function (i) { return numeric[i]; }), rows: rows };
        };
        var allRows = function () {
            if (!foot.querySelector('.lf-pages')) return Promise.resolve(grab(table));   // everything is on this page
            var url = new URL(location.href);
            url.searchParams.set('per_page', 'all');
            url.searchParams.delete('page');
            return fetch(url, { credentials: 'same-origin' }).then(function (r) { return r.text(); }).then(function (html) {
                var doc = new DOMParser().parseFromString(html, 'text/html');
                var f = doc.querySelector('[data-list-foot]');
                var w = f && f.previousElementSibling;
                var t = w && (w.tagName === 'TABLE' ? w : w.querySelector('table'));
                return grab(t || table);
            });
        };
        var title = clean(document.title.split('|')[0]) || 'List';
        var fileName = title.replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '-').toLowerCase() || 'list';
        var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };

        foot.querySelectorAll('[data-export]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                closePop();
                var kind = btn.dataset.export;
                var win = kind === 'print' ? window.open('', '_blank') : null;   // open now, or the browser blocks it
                if (win) win.document.write('<p style="font-family:sans-serif">Getting the rows ...</p>');
                allRows().then(function (data) {
                    if (kind === 'csv') {
                        var csv = [data.head].concat(data.rows.map(function (row) {
                            return row.map(function (v, i) {   // money / qty columns as plain numbers for Excel
                                var n = v.replace(/[₹,\s]/g, '');
                                return data.num[i] && /^-?\d+(\.\d+)?%?$/.test(n) ? n : v;
                            });
                        })).map(function (row) {
                            return row.map(function (v) { return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(',');
                        }).join('\r\n');
                        var a = document.createElement('a');
                        a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }));
                        a.download = fileName + '.csv';
                        document.body.appendChild(a);
                        a.click();
                        setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
                    } else if (win) {
                        var cells = function (row, tag) {
                            return row.map(function (v, i) { return '<' + tag + (data.num[i] ? ' class="n"' : '') + '>' + esc(v) + '</' + tag + '>'; }).join('');
                        };
                        win.document.open();
                        win.document.write('<!doctype html><html><head><meta charset="utf-8"><title>' + esc(title) + '</title><style>' +
                            'body{font:12px/1.4 Arial,sans-serif;color:#111;margin:16px}h1{font-size:16px;margin:0 0 4px}' +
                            'p{margin:0 0 10px;color:#555}table{border-collapse:collapse;width:100%}' +
                            'th,td{border:1px solid #bbb;padding:4px 6px;text-align:left;vertical-align:top}' +
                            'th{background:#eef1f6}.n{text-align:right;white-space:nowrap}@page{size:landscape;margin:10mm}' +
                            '</style></head><body><h1>GLOBAL PRINTERS · ' + esc(title) + '</h1><p>' + data.rows.length +
                            ' rows · ' + esc(new Date().toLocaleString('en-IN')) + '</p><table><thead><tr>' + cells(data.head, 'th') +
                            '</tr></thead><tbody>' + data.rows.map(function (r) { return '<tr>' + cells(r, 'td') + '</tr>'; }).join('') +
                            '</tbody></table></body></html>');
                        win.document.close();
                        win.focus();
                        win.print();
                    }
                }).catch(function () {
                    if (win) win.close();
                    alert('Could not export the list. Please try again.');
                });
            });
        });
    });

    /* ---------- Customer form: Rate master rows (+ adds a row under, bin removes) and the History pop-up ---------- */
    var rateTable = document.getElementById('rateTable'), rateTpl = document.getElementById('rateRowTpl');
    if (rateTable && rateTpl) {
        var rateBody = rateTable.tBodies[0], rateTotal = document.getElementById('id_rate-TOTAL_FORMS');
        var renumber = function () {
            var n = 0;
            rateBody.querySelectorAll('tr.rate-row').forEach(function (row) {
                if (!row.hidden) row.querySelector('[data-sno]').textContent = ++n;
            });
        };
        var newRow = function () {
            var index = parseInt(rateTotal.value, 10) || 0;
            var holder = document.createElement('tbody');
            holder.innerHTML = rateTpl.innerHTML.replace(/__prefix__/g, index).trim();
            rateTotal.value = index + 1;
            return holder.firstElementChild;
        };
        rateTable.addEventListener('click', function (e) {
            var add = e.target.closest('[data-rate-add]'), del = e.target.closest('[data-rate-del]');
            if (add) {
                var row = newRow();
                add.closest('tr').after(row);
                renumber();
                row.querySelector('select').focus();
            } else if (del) {
                var tr = del.closest('tr'), box = tr.querySelector('.rm-del-box input[type="checkbox"]'),
                    saved = tr.querySelector('input[type="hidden"][name$="-id"]');
                if (saved && saved.value) { box.checked = true; tr.hidden = true; }   // saved rate: delete on Save
                else { tr.querySelectorAll('select, input:not([type="hidden"])').forEach(function (el) { el.value = ''; }); tr.hidden = true; }
                if (!rateBody.querySelector('tr.rate-row:not([hidden])')) rateBody.appendChild(newRow());   // always one row to type in
                renumber();
            }
        });
        renumber();
    }
    document.querySelectorAll('[data-open-dialog]').forEach(function (btn) {
        var dlg = document.getElementById(btn.dataset.openDialog);
        if (!dlg || typeof dlg.showModal !== 'function') return;
        btn.addEventListener('click', function () { dlg.showModal(); });
        dlg.querySelectorAll('[data-close-dialog]').forEach(function (c) { c.addEventListener('click', function () { dlg.close(); }); });
        dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
    });

    /* ---------- List rows come in one after another (CSS row-in uses --i; after 20 rows all together) ---------- */
    document.querySelectorAll('.table tbody').forEach(function (body) {
        Array.prototype.forEach.call(body.rows, function (row, n) { row.style.setProperty('--i', Math.min(n, 20)); });
    });

    /* ---------- Sorting: click a column header of any list (.table) -> A-Z / 1-9, click again -> Z-A / 9-1 ----------
       Numbers (₹ 1,200 / 18%), dates (07-Dec-2026, 30-10-2026), codes (PR-0149) and text each sort the right way;
       blank / "-" always go last. Sorts the rows shown on the page; remembered for this page in this tab. */
    (function () {
        var MONTHS = { jan: 0, feb: 1, mar: 2, apr: 3, may: 4, jun: 5, jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11 };
        var cellText = function (td) {
            if (!td) return '';
            if (td.dataset.sort !== undefined) return td.dataset.sort;
            var sel = td.querySelector('select');
            if (sel && sel.selectedIndex >= 0) return sel.options[sel.selectedIndex].text.trim();
            return (td.textContent || '').replace(/\s+/g, ' ').trim();
        };
        var asNumber = function (t) {
            var c = t.replace(/[₹,%\s]/g, '').replace(/^Rs\.?/i, '');
            return /^[-+]?\d+(\.\d+)?$/.test(c) ? parseFloat(c) : null;
        };
        var asDate = function (t) {
            var m = t.match(/(\d{1,2})[-\/ ]([A-Za-z]{3})[a-z]*[-\/ ](\d{4})/);
            if (m && MONTHS[m[2].toLowerCase()] !== undefined) return new Date(+m[3], MONTHS[m[2].toLowerCase()], +m[1]).getTime();
            m = t.match(/(\d{1,2})[-\/.](\d{1,2})[-\/.](\d{4})/);
            if (m) return new Date(+m[3], +m[2] - 1, +m[1]).getTime();
            m = t.match(/(\d{4})-(\d{2})-(\d{2})/);
            return m ? new Date(+m[1], +m[2] - 1, +m[3]).getTime() : null;
        };
        var blank = function (t) { return t === '' || t === '-' || t === '—' || t === '–'; };

        document.querySelectorAll('table.table:not(.no-sort)').forEach(function (table, tIndex) {
            var head = table.tHead && table.tHead.rows[table.tHead.rows.length - 1], body = table.tBodies[0];
            if (!head || !body) return;
            var key = 'sort:' + location.pathname + ':' + tIndex;
            var dataRows = function () {
                return Array.prototype.filter.call(body.rows, function (r) {
                    return !(r.cells.length === 1 && r.cells[0].colSpan > 1);   // skip "No records" rows
                });
            };
            var sortBy = function (col, dir, th) {
                var rows = dataRows();
                if (rows.length < 2) return;
                var vals = rows.map(function (r) { return cellText(r.cells[col]); });
                var filled = vals.filter(function (v) { return !blank(v); });
                var kind = filled.length && filled.every(function (v) { return asNumber(v) !== null; }) ? 'num'
                         : filled.length && filled.every(function (v) { return asDate(v) !== null; }) ? 'date' : 'text';
                var keyed = rows.map(function (r, n) {
                    var v = vals[n];
                    return { row: r, n: n, empty: blank(v),
                             v: kind === 'num' ? asNumber(v) : kind === 'date' ? asDate(v) : v.toLowerCase() };
                });
                keyed.sort(function (a, b) {
                    if (a.empty !== b.empty) return a.empty ? 1 : -1;            // blanks last either way
                    var c = kind === 'text' ? a.v.localeCompare(b.v, undefined, { numeric: true }) : a.v - b.v;
                    return (c || a.n - b.n) * (c ? dir : 1);
                });
                keyed.forEach(function (k, n) { k.row.style.setProperty('--i', Math.min(n, 20)); body.appendChild(k.row); });
                Array.prototype.forEach.call(head.cells, function (h) { h.classList.remove('sort-asc', 'sort-desc'); h.removeAttribute('aria-sort'); });
                th.classList.add(dir > 0 ? 'sort-asc' : 'sort-desc');
                th.setAttribute('aria-sort', dir > 0 ? 'ascending' : 'descending');
                try { sessionStorage.setItem(key, col + ':' + dir); } catch (e) { /* private mode */ }
            };
            Array.prototype.forEach.call(head.cells, function (th, col) {
                if (!(th.textContent || '').trim() || th.querySelector('input') || th.classList.contains('no-sort')) return;
                th.classList.add('th-sort');
                th.tabIndex = 0;
                th.title = 'Click to sort';
                var go = function () { sortBy(col, th.classList.contains('sort-asc') ? -1 : 1, th); };
                th.addEventListener('click', function (e) { if (!e.target.closest('a, button')) go(); });
                th.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
            });
            var saved = null;
            try { saved = sessionStorage.getItem(key); } catch (e) { saved = null; }
            if (saved) {
                var parts = saved.split(':'), th = head.cells[+parts[0]];
                if (th && th.classList.contains('th-sort')) sortBy(+parts[0], +parts[1], th);
            }
        });
    })();

    /* ---------- Wide lists: ‹ › buttons on hover; resting the mouse on one scrolls the table that way, a click jumps ----------
       Shown only when the table is wider than the box; the left one hides at the start, the right one at the end. */
    document.querySelectorAll('.table-wrap').forEach(function (wrap) {
        if (!wrap.querySelector('table.table')) return;
        var shell = document.createElement('div');
        shell.className = 'tw-shell';
        wrap.parentNode.insertBefore(shell, wrap);
        shell.appendChild(wrap);
        var mk = function (dir) {
            var b = document.createElement('button');
            b.type = 'button';
            b.className = 'tw-btn tw-' + dir;
            b.setAttribute('aria-label', dir === 'left' ? 'Scroll the list left' : 'Scroll the list right');
            b.innerHTML = dir === 'left' ? '&#8249;' : '&#8250;';
            b.addEventListener('click', function (e) {
                e.stopPropagation();
                wrap.scrollBy({ left: (dir === 'left' ? -1 : 1) * Math.max(200, wrap.clientWidth * 0.7), behavior: 'smooth' });
            });
            // Hover = keep scrolling that way (speeds up a little the longer the mouse stays), stop on leave / at the end
            var timer = null, started = 0;
            var step = function (now) {
                if (!started) started = now;
                var speed = Math.min(6 + (now - started) / 60, 22);      // px per frame
                wrap.scrollLeft += dir === 'left' ? -speed : speed;
                var max = wrap.scrollWidth - wrap.clientWidth;
                if ((dir === 'left' && wrap.scrollLeft <= 0) || (dir === 'right' && wrap.scrollLeft >= max)) { timer = null; return; }
                timer = requestAnimationFrame(step);
            };
            b.addEventListener('mouseenter', function () { if (!timer) { started = 0; timer = requestAnimationFrame(step); } });
            b.addEventListener('mouseleave', function () { if (timer) cancelAnimationFrame(timer); timer = null; });
            shell.appendChild(b);
            return b;
        };
        var left = mk('left'), right = mk('right');
        var update = function () {
            var max = wrap.scrollWidth - wrap.clientWidth;
            shell.classList.toggle('tw-wide', max > 4);
            left.hidden = wrap.scrollLeft <= 4;
            right.hidden = wrap.scrollLeft >= max - 4;
        };
        wrap.addEventListener('scroll', update, { passive: true });
        window.addEventListener('resize', update);
        update();
    });

    /* Desk count badges: grey when there is nothing waiting */
    document.querySelectorAll('.pillnav .pill-count').forEach(function (b) {
        if ((b.textContent || '').trim() === '0') b.classList.add('is-zero');
    });

    /* ---------- Nav bar: a soft highlight glides to the menu under the mouse (computers only) ---------- */
    (function () {
        var nav = document.getElementById('pillnav');
        if (!nav || !window.matchMedia('(min-width: 1200px) and (hover: hover)').matches) return;
        var glider = document.createElement('span');
        glider.className = 'nav-glider';
        glider.setAttribute('aria-hidden', 'true');
        nav.insertBefore(glider, nav.firstChild);
        var moveTo = function (group) {
            // offset* are in the nav's own (zoomed) CSS px, so the page zoom does not matter here
            glider.style.width = group.offsetWidth + 'px';
            glider.style.height = group.offsetHeight + 'px';
            glider.style.transform = 'translate(' + group.offsetLeft + 'px,' + group.offsetTop + 'px)';
        };
        var first = true;
        nav.querySelectorAll(':scope > .pill-group').forEach(function (group) {
            group.addEventListener('mouseenter', function () {
                // also over the open page's pill (it covers the glider), so the glide never stops and restarts
                if (first || !glider.classList.contains('is-on')) {    // appear in place, no slide from far away
                    glider.style.transition = 'none';
                    moveTo(group);
                    void glider.offsetWidth;
                    glider.style.transition = '';
                    first = false;
                } else {
                    moveTo(group);
                }
                glider.classList.add('is-on');
            });
        });
        nav.addEventListener('mouseleave', function () { glider.classList.remove('is-on'); });
        // after a click the new page opens with the mouse still on the bar: show the glider there straight away
        requestAnimationFrame(function () {
            var hovered = nav.querySelector(':scope > .pill-group:hover');
            if (hovered) hovered.dispatchEvent(new MouseEvent('mouseenter'));
        });
    })();

    /* ---------- Nav dropdowns: highlight the page you are on (best URL match: same path + same ?filter,
       then same path, then the longest list path the page sits under, e.g. /customers/5/ -> Customer list) ---------- */
    (function () {
        var here = location.pathname, query = location.search;
        var best = null, bestScore = 0;
        document.querySelectorAll('#pillnav .dd-menu a[href]').forEach(function (a) {
            var url;
            try { url = new URL(a.getAttribute('href'), location.href); } catch (e) { return; }
            if (url.origin !== location.origin) return;
            var path = url.pathname, score = 0;
            if (path === here) {
                score = url.search === query ? 3000 : (url.search ? 0 : 2000);
            } else if (path.length > 5 && here.indexOf(path) === 0 && !url.search && path.split('/').length > 3) {
                score = 1000 + path.length;                              // page under this list
            }
            if (score > bestScore) { best = a; bestScore = score; }
        });
        if (best) {
            best.classList.add('is-current');
            best.setAttribute('aria-current', 'page');
            // long menus scroll: when this menu opens, bring the current page into view
            var menu = best.closest('.dd-menu'), group = best.closest('.pill-group');
            if (group) group.addEventListener('click', function () {
                setTimeout(function () {
                    if (menu && !menu.hidden && menu.scrollHeight > menu.clientHeight) {
                        menu.scrollTop = Math.max(0, best.offsetTop - menu.clientHeight / 2 + best.offsetHeight / 2);
                    }
                }, 30);
            });
        }
    })();
    /* ---------- Job card: Attachment cell shows the picked file name ---------- */
    document.querySelectorAll('.jc-file-btn input[type=file]').forEach(function (input) {
        input.addEventListener('change', function () {
            var btn = input.closest('.jc-file-btn'), label = btn.querySelector('[data-file-name]');
            var file = input.files && input.files[0];
            label.textContent = file ? file.name : 'Attach file';
            btn.title = file ? file.name : 'PDF, image, CDR, AI, PSD or ZIP, up to 20 MB';
            btn.classList.toggle('has-file', !!file);
        });
    });

    /* ---------- Job card: show only the sections the picked Product type needs (set in Master > Product types) ---------- */
    (function () {
        var mapEl = document.getElementById('jcSections'), pick = document.getElementById('id_product_type');
        if (!mapEl || !pick) return;
        var map = JSON.parse(mapEl.textContent || '{}');
        function apply() {
            var hide = map[pick.value] || [];
            document.querySelectorAll('[data-jc-section]').forEach(function (el) {
                var off = hide.indexOf(el.getAttribute('data-jc-section')) !== -1;
                if (off === el.hidden) return;
                el.hidden = off;
                if (!off) { el.classList.remove('jc-sec-in'); void el.offsetWidth; el.classList.add('jc-sec-in'); }
            });
            document.querySelectorAll('.jc-row2').forEach(function (row) {
                var shown = Array.prototype.filter.call(row.children, function (c) { return !c.hidden; }).length;
                row.classList.toggle('jc-row2-one', shown === 1);
                row.hidden = shown === 0;
            });
        }
        pick.addEventListener('change', apply);
        apply();
    })();

    /* ---------- Job card: the picked customer's earlier jobs, "Reprint" copies one into the form ---------- */
    (function () {
        var box = document.getElementById('jcHistory'), pick = document.getElementById('id_customer');
        if (!box || !pick || !pick.form) return;
        var form = pick.form, body = box.querySelector('tbody'), empty = box.querySelector('.jc-h-empty');
        var nameEl = box.querySelector('[data-h-name]'), cards = {}, asked = 0;
        var esc = function (t) { var d = document.createElement('div'); d.textContent = t == null ? '' : String(t); return d.innerHTML; };
        function put(name, value) {
            var el = form.elements[name];
            if (!el) return;
            if (Array.isArray(value)) {                       // multi-pick (Binding work)
                Array.prototype.forEach.call(el.options, function (o) { o.selected = value.indexOf(o.value) !== -1; });
                el.dispatchEvent(new Event('change', { bubbles: true }));
                return;
            }
            value = value == null ? '' : String(value);
            if (el.tagName === 'SELECT') {
                if (value && !Array.prototype.some.call(el.options, function (o) { return o.value === value; })) {
                    el.add(new Option(value, value));        // e.g. an old job name no longer in Items
                }
                el.value = value;
                el.dispatchEvent(new Event('change', { bubbles: true }));
            } else if (el.tagName) {
                el.value = value;
                el.dispatchEvent(new Event('input', { bubbles: true }));
            } else {                                          // radio group
                Array.prototype.forEach.call(el, function (r) { r.checked = r.value === value; });
                var on = Array.prototype.find.call(el, function (r) { return r.checked; });
                if (on) on.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }
        function load() {
            var id = pick.value, mine = ++asked;
            if (!id) { box.hidden = true; return; }
            fetch(box.dataset.url.replace(/\/0\/jobs\/$/, '/' + id + '/jobs/'), { headers: { 'X-Requested-With': 'fetch' }, credentials: 'same-origin' })
                .then(function (r) { return r.ok ? r.json() : null; })
                .then(function (data) {
                    if (mine !== asked || !data) return;
                    cards = {};
                    nameEl.textContent = '· ' + data.customer;
                    body.innerHTML = data.cards.map(function (c) {
                        cards[c.pk] = c;
                        return '<tr><td><a href="/erp/production/cards/' + c.pk + '/" target="_blank" rel="noopener">' + esc(c.card_no) + '</a></td>' +
                            '<td>' + esc(c.date) + '</td><td class="jc-wide">' + esc(c.job) + '</td><td>' + esc(c.size || '-') + '</td>' +
                            '<td class="num">' + esc(c.qty) + '</td><td class="num">' + esc(c.total) + '</td><td>' + esc(c.status) + '</td>' +
                            '<td><button type="button" class="btn btn-sm jc-reprint" data-reprint="' + c.pk + '">Reprint</button></td></tr>';
                    }).join('');
                    body.closest('table').hidden = !data.cards.length;
                    empty.hidden = !!data.cards.length;
                    box.hidden = false;
                    box.classList.remove('jc-sec-in'); void box.offsetWidth; box.classList.add('jc-sec-in');
                })
                .catch(function () { box.hidden = true; });
        }
        body.addEventListener('click', function (e) {
            var btn = e.target.closest('[data-reprint]');
            if (!btn) return;
            var c = cards[btn.dataset.reprint];
            if (!c) return;
            Object.keys(c.fill).forEach(function (name) { put(name, c.fill[name]); });
            body.querySelectorAll('tr').forEach(function (tr) { tr.classList.remove('is-picked'); });
            btn.closest('tr').classList.add('is-picked');
            btn.textContent = 'Filled ✓';
            setTimeout(function () { btn.textContent = 'Reprint'; }, 1600);
        });
        pick.addEventListener('change', load);
        if (pick.value) load();
    })();

    /* ---------- Material requirement entry: pick card, add / remove rows, live Total req ---------- */
    (function () {
        var form = document.getElementById('reqForm');
        if (!form) return;
        var go = form.querySelector('[data-go-card]');
        if (go) go.addEventListener('change', function () { if (go.value) window.location = go.value; });
        var body = form.querySelector('#reqTable tbody'), tpl = document.getElementById('reqRowTpl');
        var total = form.querySelector('[name="req-TOTAL_FORMS"]');
        function calc(row) {
            var v = function (k) { var el = row.querySelector('[name$="-' + k + '"]'); return el ? parseFloat(el.value) : NaN; };
            var qty = row.querySelector('[name$="-qty"]');
            if (!qty) return;
            var copies = v('copies'), ups = v('ups'), waste = v('waste_pct') || 0;
            if (copies > 0 && ups > 0) {
                var sheets = Math.ceil(copies / ups);
                qty.placeholder = String(sheets + (waste > 0 ? Math.ceil(sheets * waste / 100) : 0));
            } else {
                qty.placeholder = 'Auto';
            }
        }
        form.addEventListener('input', function (e) { var row = e.target.closest('.mr-row'); if (row) calc(row); });
        body.querySelectorAll('.mr-row').forEach(calc);
        var add = document.querySelector('[data-add-req]');
        if (add && tpl && total) add.addEventListener('click', function () {
            var i = parseInt(total.value, 10) || 0;
            var html = tpl.innerHTML.replace(/__prefix__/g, String(i)).replace(/__n__/g, String(body.rows.length + 1));
            body.insertAdjacentHTML('beforeend', html);
            total.value = i + 1;
            var row = body.rows[body.rows.length - 1];
            row.classList.add('jc-sec-in');
            var sel = row.querySelector('select');
            if (sel) sel.focus();
        });
        body.addEventListener('click', function (e) {
            var del = e.target.closest('[data-del-req]');
            if (!del) return;
            var row = del.closest('tr');
            row.querySelectorAll('input, select').forEach(function (el) { if (el.type !== 'hidden') el.value = ''; });
            row.hidden = true;                       // an empty extra row is skipped on save
        });
    })();

    /* ---------- Material issue form: add / drop job cards, requirement issue / excess per row ---------- */
    (function () {
        var form = document.getElementById('issueForm');
        if (!form) return;
        var pick = form.querySelector('[data-add-card]');
        function open(ids) {
            var base = pick.dataset.base;
            window.location = ids.length ? base + '?cards=' + ids.join(',') : base;
        }
        var ids = (pick && pick.dataset.cards ? pick.dataset.cards.split(',') : []).filter(Boolean);
        if (pick) pick.addEventListener('change', function () { if (pick.value) open(ids.concat([pick.value])); });
        form.querySelectorAll('[data-drop-card]').forEach(function (a) {
            a.addEventListener('click', function (e) {
                e.preventDefault();
                open(ids.filter(function (x) { return x !== a.dataset.dropCard; }));
            });
        });
        var fmt = function (n) { return n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
        function sum() {
            var t = { in: 0, req: 0, excess: 0 };
            form.querySelectorAll('tr[data-bal]').forEach(function (tr) {
                var bal = parseFloat(tr.dataset.bal) || 0, q = parseFloat(tr.querySelector('[data-issue-qty]').value) || 0;
                var req = Math.min(q, bal), ex = Math.max(q - bal, 0);
                tr.querySelector('[data-out="req"]').textContent = fmt(req);
                var exCell = tr.querySelector('[data-out="excess"]');
                exCell.textContent = fmt(ex);
                exCell.classList.toggle('late-text', ex > 0);
                t.in += q; t.req += req; t.excess += ex;
            });
            ['in', 'req', 'excess'].forEach(function (k) { var el = form.querySelector('[data-sum="' + k + '"]'); if (el) el.textContent = fmt(t[k]); });
            var big = form.querySelector('[data-sum="in2"]');
            if (big) big.textContent = fmt(t.in);
        }
        form.addEventListener('input', function (e) { if (e.target.matches('[data-issue-qty]')) sum(); });
        form.addEventListener('click', function (e) {
            var b = e.target.closest('[data-fill-bal]');
            if (!b) return;
            var tr = b.closest('tr'), input = tr.querySelector('[data-issue-qty]');
            input.value = parseFloat(tr.dataset.bal) || '';
            sum();
        });
        sum();
    })();

    /* ---------- Forms with data-confirm ask before they post (e.g. Undo an issue) ---------- */
    document.addEventListener('submit', function (e) {
        var f = e.target;
        if (f.matches && f.matches('form[data-confirm]') && !window.confirm(f.dataset.confirm)) e.preventDefault();
    });

})();
