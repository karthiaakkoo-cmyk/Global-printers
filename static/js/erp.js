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

    /* ---------- Sub menus inside a nav dropdown (Consumable > Purchase / Stock / Job flow) ----------
       Desktop: hover opens the side list. Touch / small screens: click the row to open it.
       The side list opens to the left when there is no room on the right. */
    document.querySelectorAll('.dd-sub').forEach(function (sub) {
        var btn = sub.querySelector('.dd-sub-btn');
        function place() {
            var r = sub.getBoundingClientRect();
            sub.classList.toggle('dd-flip', r.right + 240 > window.innerWidth);
        }
        function setOpen(open) {
            sub.classList.toggle('open', open);
            btn.setAttribute('aria-expanded', String(open));
        }
        sub.addEventListener('mouseenter', function () {
            place();
            sub.parentNode.querySelectorAll('.dd-sub.open').forEach(function (o) {
                if (o !== sub) { o.classList.remove('open'); o.querySelector('.dd-sub-btn').setAttribute('aria-expanded', 'false'); }
            });
        });
        btn.addEventListener('click', function (e) {
            e.stopPropagation();
            place();
            var open = !sub.classList.contains('open');
            sub.parentNode.querySelectorAll('.dd-sub.open').forEach(function (o) {
                o.classList.remove('open'); o.querySelector('.dd-sub-btn').setAttribute('aria-expanded', 'false');
            });
            setOpen(open);
        });
    });
    // when the dropdown opens, the side list with the page you are on is shown first
    document.querySelectorAll('.dd-has-sub').forEach(function (menu) {
        var caret = menu.closest('.dropdown').querySelector('[data-dropdown]');
        if (!caret) return;
        caret.addEventListener('click', function () {
            setTimeout(function () {
                menu.querySelectorAll('.dd-sub').forEach(function (sub) {
                    var here = !!sub.querySelector('a.is-current');
                    if (here) { var r = sub.getBoundingClientRect(); sub.classList.toggle('dd-flip', r.right + 240 > window.innerWidth); }
                    sub.classList.toggle('open', here);
                    sub.querySelector('.dd-sub-btn').setAttribute('aria-expanded', String(here));
                });
            }, 0);
        });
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
        // Department rights. Three layouts of the same ticks (saved in this browser):
        //  Cards     - every menu as a card, a ticked page shows its action chips
        //  Accordion - a tile per menu; open one: pages on the left, the picked page's actions on the right
        //  Tabs      - the same two panes, menus as tabs
        var list = function (scope, sel) { return Array.prototype.slice.call(scope.querySelectorAll(sel)); };
        var acts = function (scope) { return list(scope, 'input[data-act]'); };
        var onCount = function (items) { return items.filter(function (c) { return c.checked; }).length; };
        var set = function (items, value) { items.forEach(function (c) { c.checked = value; }); };
        var cards = list(rightsForm, '[data-card]');
        var tiles = list(rightsForm, '[data-tile]');
        var tabs = list(rightsForm, '[data-tab-i]');
        var pmStore = function (k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } };
        var view = pmStore('pmView') || 'accordion';
        var active = parseInt(pmStore('pmCard') || '0', 10) || 0;
        var open = true;                                   // accordion: a tile is open
        list(rightsForm, '[data-page]').forEach(function (row) { row._chips = row.querySelector('.pm-chips'); });
        // Two panes: the left lists the groups (People and access, Parties ...), the right shows every page of the
        // picked group with its action chips, so nothing needs a page-by-page click
        cards.forEach(function (card) {
            var body = card.querySelector('.pm-body'), nav = document.createElement('div');
            nav.className = 'pm-gnav';
            card._groups = list(card, '[data-group]');
            card._groups.forEach(function (g, gi) {
                g._mark = document.createComment('group');
                g.parentNode.insertBefore(g._mark, g);
                var label = g.querySelector('.pm-glabel');
                var b = document.createElement('button');
                b.type = 'button';
                b.className = 'pm-gbtn';
                b.innerHTML = '<span class="pm-gname"></span><span class="pm-gn"></span>';
                b.querySelector('.pm-gname').textContent = label ? label.textContent.trim() : card.querySelector('.pm-head-name span').textContent;
                b.addEventListener('click', function () { pick(card, g); });
                g._btn = b;
                nav.appendChild(b);
            });
            body.parentNode.insertBefore(nav, body);
        });

        var pageActs = function (row) { return row._chips ? acts(row._chips) : []; };
        var refreshCard = function (card, i) {
            var rows = list(card, '[data-page]');
            rows.forEach(function (row) {
                var items = pageActs(row), on = onCount(items);
                row.classList.toggle('on', on > 0);
                row.querySelector('[data-page-all]').checked = on > 0;
                row.querySelector('[data-page-n]').textContent = on;
                var all = row._chips.querySelector('[data-all]');
                if (all) all.classList.toggle('is-on', on === items.length);
            });
            var pagesOn = rows.filter(function (r) { return r.classList.contains('on'); }).length;
            card.querySelector('[data-card-on]').textContent = pagesOn;
            var any = card.querySelector('[data-card-any]');
            any.checked = pagesOn > 0;
            any.indeterminate = pagesOn > 0 && pagesOn < rows.length;
            var items = acts(card), on = onCount(items);
            card.querySelector('[data-card-all]').checked = items.length > 0 && on === items.length;
            var pct = items.length ? Math.round(on * 100 / items.length) : 0;
            var tile = tiles[i];
            if (tile) {
                tile.querySelector('[data-tile-switch]').checked = on > 0;
                tile.querySelector('[data-tile-pct]').textContent = pct + '%';
                tile.querySelector('[data-tile-on]').textContent = on;
                tile.querySelector('[data-tile-bar]').style.width = pct + '%';
                tile.classList.toggle('full', pct === 100);
                tile.classList.toggle('none', on === 0);
            }
            if (tabs[i]) tabs[i].querySelector('[data-tab-on]').textContent = on + '/' + items.length;
            (card._groups || []).forEach(function (g) {
                var gr = list(g, '[data-page]'), gOn = gr.filter(function (r) { return r.classList.contains('on'); }).length;
                g._btn.querySelector('.pm-gn').textContent = gOn + '/' + gr.length;
                g._btn.classList.toggle('full', gOn === gr.length);
                g._btn.classList.toggle('none', gOn === 0);
            });
            if (card._sel && card.classList.contains('pm-split')) {
                var p = acts(card._sel);
                card.querySelector('[data-dall]').checked = p.length > 0 && onCount(p) === p.length;
            }
        };
        var refreshAll = function () {
            cards.forEach(refreshCard);
            rightsForm.querySelector('[data-screens-on]').textContent = list(rightsForm, '[data-page].on').length;
        };

        var putBack = function (card) {
            (card._groups || []).forEach(function (g) {
                if (g._mark.nextSibling !== g) g._mark.parentNode.insertBefore(g, g._mark.nextSibling);
                g.classList.remove('sel');
                g._btn.classList.remove('on');
            });
        };
        var pick = function (card, group) {
            putBack(card);
            card._sel = group || null;
            if (!group) return;
            group.classList.add('sel');
            group._btn.classList.add('on');
            card.querySelector('[data-dslot]').appendChild(group);
            var name = group._btn.querySelector('.pm-gname').textContent;
            card.querySelector('[data-dname]').textContent = name;
            refreshCard(card, cards.indexOf(card));
        };
        var apply = function () {
            rightsForm.dataset.view = view;
            list(rightsForm, '[data-view]').forEach(function (b) { b.classList.toggle('on', b.dataset.view === view); });
            cards.forEach(function (card, i) {
                var split = view !== 'cards';
                card.classList.toggle('pm-split', split);
                card.hidden = split && (i !== active || (view === 'accordion' && !open));
                if (!split) { putBack(card); return; }
                if (i === active) {
                    var sel = card._sel && !card._sel.hidden ? card._sel
                        : card._groups.filter(function (g) { return !g.hidden; })[0];
                    pick(card, sel);
                }
            });
            tiles.forEach(function (t, i) { t.classList.toggle('open', view === 'accordion' && open && i === active); });
            tabs.forEach(function (t, i) { t.classList.toggle('on', i === active); t.setAttribute('aria-selected', String(i === active)); });
            refreshAll();
        };
        var choose = function (i) {
            if (view === 'accordion' && i === active) open = !open; else { active = i; open = true; }
            pmStore('pmCard', String(active));
            apply();
        };
        list(rightsForm, '[data-view]').forEach(function (b) {
            b.addEventListener('click', function () { view = b.dataset.view; open = true; pmStore('pmView', view); apply(); });
        });
        tiles.forEach(function (t, i) {
            t.addEventListener('click', function (e) { if (!e.target.closest('.pm-switch')) choose(i); });
            t.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); choose(i); } });
        });
        tabs.forEach(function (t, i) { t.addEventListener('click', function () { if (i !== active) choose(i); }); });

        rightsForm.addEventListener('change', function (e) {
            var t = e.target, card = t.closest('[data-card]');
            if (t.matches('[data-page-all]')) {
                set(pageActs(t.closest('[data-page]')), t.checked);   // tick the page: every action on
            } else if (t.matches('[data-card-any]') || t.matches('[data-card-all]')) {
                set(acts(card), t.checked);
            } else if (t.matches('[data-dall]')) {
                if (card._sel) set(acts(card._sel), t.checked);   // every page of the open group
            } else if (t.matches('[data-tile-switch]')) {
                set(acts(cards[tiles.indexOf(t.closest('[data-tile]'))]), t.checked);
            }
            refreshAll();
        });
        rightsForm.addEventListener('click', function (e) {
            var all = e.target.closest('[data-all]');
            if (all) {
                var row = all.closest('[data-page]');
                var items = pageActs(row);
                set(items, onCount(items) !== items.length);
                refreshAll();
                return;
            }
            var every = e.target.closest('[data-every]');
            if (every) { set(acts(rightsForm), every.dataset.every === '1'); refreshAll(); return; }
        });
        var searchBox = rightsForm.querySelector('[data-rx-search]');
        var search = function () {
            var q = (searchBox.value || '').trim().toLowerCase();
            cards.forEach(function (card, i) {
                var shown = 0;
                list(card, '[data-group]').forEach(function (g) {
                    var visible = 0;
                    list(g, '[data-page]').forEach(function (row) {
                        var match = !q || row.dataset.name.indexOf(q) !== -1;
                        row.hidden = !match;
                        if (match) visible++;
                    });
                    g.hidden = visible === 0;
                    if (g._btn) g._btn.hidden = g.hidden;
                    shown += visible;
                });
                card.querySelector('.pm-empty').hidden = shown > 0;
                card.dataset.hits = shown;
                if (tiles[i]) tiles[i].classList.toggle('dim', !!q && shown === 0);
                if (tabs[i]) tabs[i].classList.toggle('dim', !!q && shown === 0);
                if (view === 'cards') card.hidden = !!q && shown === 0;
            });
            if (q && view !== 'cards' && cards[active] && cards[active].dataset.hits === '0') {
                var first = cards.findIndex(function (c) { return c.dataset.hits !== '0'; });
                if (first >= 0) { active = first; open = true; }
            }
            if (view !== 'cards') apply();
        };
        searchBox.addEventListener('input', search);
        searchBox.addEventListener('keydown', function (e) { if (e.key === 'Enter') e.preventDefault(); });
        apply();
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
    document.querySelectorAll('.field select, .uf-field select:not([multiple]), .filters select:not([multiple]), #jobCardForm .jc-table select:not([multiple]), #jobOrderForm .jc-table select:not([multiple])').forEach(function (s) {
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
        // Columns / Export sit above the table, on the right: at the end of the filter row when the list has one
        var filters = wrap.previousElementSibling;
        if (filters && filters.matches('form.filters')) {
            tools.classList.add('lf-in-filters');
            filters.appendChild(tools);
        } else {
            var top = document.createElement('div');
            top.className = 'list-top';
            top.appendChild(tools);
            wrap.parentNode.insertBefore(top, wrap);
        }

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
        var colsPop = tools.querySelector('[data-cols-pop]');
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

        // Pop-up menus open below the button (fixed, so the panel does not cut them off)
        tools.querySelectorAll('[data-pop-btn]').forEach(function (btn) {
            var pop = btn.nextElementSibling;
            btn.addEventListener('click', function () {
                if (openPop && openPop.pop === pop) { closePop(); return; }
                closePop();
                pop.hidden = false;
                btn.setAttribute('aria-expanded', 'true');
                var r = btn.getBoundingClientRect(), z = zoomOf(btn);
                var h = pop.offsetHeight * z, w = pop.offsetWidth * z;
                var y = r.bottom + 6 + h > window.innerHeight - 8 && r.top - h - 6 >= 8 ? r.top - h - 6 : r.bottom + 6;
                pop.style.top = Math.max(8, y) / z + 'px';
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

        tools.querySelectorAll('[data-export]').forEach(function (btn) {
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
    document.addEventListener('change', function (e) {      // also for rows added later ("+ Add")
        var input = e.target;
        if (!input.matches || !input.matches('.jc-file-btn input[type=file]')) return;
        var btn = input.closest('.jc-file-btn'), label = btn.querySelector('[data-file-name]');
        var file = input.files && input.files[0];
        label.textContent = file ? file.name : 'Attach file';
        btn.title = file ? file.name : 'PDF, image, CDR, AI, PSD or ZIP, up to 20 MB';
        btn.classList.toggle('has-file', !!file);
    });

    /* ---------- Job card: show only the sections the picked Product type needs (set in Master > Product types),
       plus the paper Job Order Form boxes (1st-4th copy, set) for the types
       that use them (e.g. Multi colour offset). Hidden boxes stay in the form, so their values are kept. ---------- */
    (function () {
        var mapEl = document.getElementById('jcSections'), pick = document.getElementById('id_product_type');
        if (!mapEl || !pick) return;
        var map = JSON.parse(mapEl.textContent || '{}');
        var paperEl = document.getElementById('jcPaperTypes');
        var paperTypes = paperEl ? JSON.parse(paperEl.textContent || '[]') : [];
        var coverEl = document.getElementById('jcCoverTypes');                // Cover form: Multi / Single colour
        var coverTypes = coverEl ? JSON.parse(coverEl.textContent || '[]') : [];
        var routeEl = document.getElementById('jcRouteTypes');
        var routeTypes = routeEl ? JSON.parse(routeEl.textContent || '{}') : {};
        // Job type (Master > Job types): a desk it skips hides that desk's boxes, on top of the Product type
        var kindEl = document.getElementById('jcKindDesks'), kindPick = document.getElementById('id_job_kind');
        var kindMap = kindEl ? JSON.parse(kindEl.textContent || '{}') : {};
        var jcForm = document.getElementById('jobCardForm'), jcHead = jcForm && jcForm.querySelector('.jc-head');
        ['print_colour', 'plate_type', 'plate_kind'].forEach(function (code) {   // header boxes of the Printing desk
            var el = document.getElementById('id_' + code);
            while (el && jcHead && el.parentElement !== jcHead) el = el.parentElement;
            if (el) el.classList.add('jk-print');
        });
        var prev = document.getElementById('jcPrev');
        if (prev) prev.classList.add('jk-print');
        ['processing_type', 'print_colour', 'plate_type', 'plate_kind'].forEach(function (code) {   // wait for the Job type
            var el = document.getElementById('id_' + code);
            while (el && jcHead && el.parentElement !== jcHead) el = el.parentElement;
            if (el) el.classList.add('jk-after');
        });
        if (prev) prev.classList.add('jk-after');
        function reveal(el, show) {
            if (show === !el.hidden) return;
            el.hidden = !show;
            if (show) { el.classList.remove('jc-sec-in'); void el.offsetWidth; el.classList.add('jc-sec-in'); }
        }
        var jcBody = document.getElementById('jcBody');
        function apply() {
            // New card: the rest comes after the Product type AND the Job type
            var ready = !!pick.value && (!kindPick || !!kindPick.value);
            var waiting = jcBody && jcBody.hasAttribute('data-needs-type');
            if (waiting) jcBody.hidden = !ready;
            if (jcForm && waiting) jcForm.classList.toggle('jk-wait', !ready);
            var hint = document.getElementById('jcPickType');
            if (hint) {
                hint.hidden = ready;
                hint.innerHTML = pick.value ? 'Now pick the <b>Job type</b> to fill in the rest of the job card.'
                                            : 'Pick the <b>Product type</b> and <b>Job type</b> above to fill in the rest of the job card.';
            }
            var hide = map[pick.value] || [];
            document.querySelectorAll('[data-jc-section]').forEach(function (el) {
                reveal(el, hide.indexOf(el.getAttribute('data-jc-section')) === -1);
            });
            var multi = paperTypes.indexOf(pick.value) !== -1;
            document.querySelectorAll('[data-jc-multi]').forEach(function (el) { reveal(el, multi); });
            var cover = coverTypes.indexOf(pick.value) !== -1;
            document.querySelectorAll('[data-jc-cover]').forEach(function (el) { reveal(el, cover); });
            var cutTypes = JSON.parse((document.getElementById('jcCutTypes') || {}).textContent || '[]');
            var cutSized = cutTypes.indexOf(pick.value) !== -1;                            // Cutting size: Show
            document.querySelectorAll('[data-jc-cutsize]').forEach(function (el) { reveal(el, cutSized); });
            var routed = Object.prototype.hasOwnProperty.call(routeTypes, pick.value);       // Work order: Show
            document.querySelectorAll('[data-jc-route]').forEach(function (el) { reveal(el, routed); });
            document.querySelectorAll('[data-jc-noroute]').forEach(function (el) { reveal(el, !routed); });  // instead of the Cutting ticks
            // Cutting: a Cover has only Die cutting; the other types only Before / After printing
            document.querySelectorAll('[data-jc-cut]').forEach(function (el) {
                el.hidden = (el.getAttribute('data-jc-cut') === 'die') !== cover;
            });
            var skip = kindPick ? (kindMap[kindPick.value] || []) : [];
            var no = function (desk) { return skip.indexOf(desk) !== -1; };
            if (no('cutting') && !routed) {
                document.querySelectorAll('[data-jc-cut-home], [data-jc-cutsize]').forEach(function (el) { reveal(el, false); });
            }
            if (no('binding')) {
                document.querySelectorAll('[data-jc-section="binding"]').forEach(function (el) { reveal(el, false); });
            }
            if (jcForm) {
                jcForm.classList.toggle('jk-no-printing', no('printing'));
                jcForm.classList.toggle('jk-no-design', no('design'));
            }
            document.querySelectorAll('.jc-col').forEach(function (col) {      // a column of cards: hidden when all are
                col.hidden = !Array.prototype.some.call(col.children, function (c) { return !c.hidden; });
            });
            document.querySelectorAll('.jc-row2').forEach(function (row) {
                var shown = Array.prototype.filter.call(row.children, function (c) { return !c.hidden; }).length;
                row.classList.toggle('jc-row2-one', shown === 1);
                row.hidden = shown === 0;
            });
        }
        if (kindPick) kindPick.addEventListener('change', apply);
        pick.addEventListener('change', apply);
        pick.addEventListener('change', function () {      // a type just picked: tick the cutting it usually needs
            var die = document.getElementById('id_die_cut'), after = document.getElementById('id_cut_after'),
                before = document.getElementById('id_cut_before');
            if (!die || !after || !before) return;
            if (coverTypes.indexOf(pick.value) !== -1) {
                die.checked = true;
            } else if (!after.checked && !before.checked) {
                after.checked = true;
            }
        });
        apply();
    })();

    /* ---------- Job card: the Job type dropdown lists only the picked Product type's job types (Master > Product
       types > Job types; a type with none lists all). A job type that does not fit is cleared. ---------- */
    (function () {
        var el = document.getElementById('jcKindTypes'), type = document.getElementById('id_product_type'),
            kind = document.getElementById('id_job_kind');
        if (!el || !type || !kind) return;
        var map = JSON.parse(el.textContent || '{}'), keep = kind.value;   // the card's own job type always shows
        function apply(clear) {
            var ok = map[type.value] || [];
            Array.prototype.forEach.call(kind.options, function (o) {
                o.hidden = !!(o.value && ok.length && ok.indexOf(o.value) === -1 && o.value !== keep);
            });
            var cur = kind.options[kind.selectedIndex];
            if (cur && cur.hidden) {
                kind.value = '';
                kind.dispatchEvent(new Event('change', { bubbles: true }));
            } else if (clear && ok.length === 1 && !kind.value) {    // only one job type: pick it
                kind.value = ok[0];
                kind.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }
        type.addEventListener('change', function () { keep = ''; apply(true); });
        apply(false);
    })();

    /* ---------- Work order picker (Cover job card, Master > Cover routes): click the departments in the order
       the job goes; click one again to take it out. The box keeps "cut,diecut,design,print,making". ---------- */
    (function () {
        document.querySelectorAll('input[data-route-pick]').forEach(function (input) {
            var steps = JSON.parse(input.getAttribute('data-steps') || '[]'), labels = {};
            if (!steps.length) {
                steps = [['design', 'Designing'], ['print', 'Printing'], ['cut', 'Cutting'], ['diecut', 'Die cutting'], ['making', 'Making']];
            }
            steps.forEach(function (st) { labels[st[0]] = st[1]; });
            var order = [];
            var ui = document.createElement('div');
            ui.className = 'rt-pick';
            ui.innerHTML = '<div class="rt-btns"></div><div class="rt-line"><div class="rt-order"></div>' +
                '<button type="button" class="btn btn-ghost btn-sm rt-clear">Clear</button></div>';
            var btnBox = ui.querySelector('.rt-btns'), orderBox = ui.querySelector('.rt-order');
            steps.forEach(function (st) {
                var b = document.createElement('button');
                b.type = 'button';
                b.className = 'rt-btn';
                b.setAttribute('data-step', st[0]);
                b.innerHTML = '<span class="rt-n"></span>' + st[1];
                b.disabled = input.disabled;
                b.addEventListener('click', function () {
                    var i = order.indexOf(st[0]);
                    if (i === -1) order.push(st[0]); else order.splice(i, 1);
                    save();
                });
                btnBox.appendChild(b);
            });
            ui.querySelector('.rt-clear').disabled = input.disabled;
            ui.querySelector('.rt-clear').addEventListener('click', function () { order = []; save(); });
            function render() {
                btnBox.querySelectorAll('.rt-btn').forEach(function (b) {
                    var i = order.indexOf(b.getAttribute('data-step'));
                    b.classList.toggle('on', i !== -1);
                    b.querySelector('.rt-n').textContent = i === -1 ? '+' : String(i + 1);
                });
                orderBox.innerHTML = order.length ? order.map(function (c, i) {
                    return '<span class="rt-chip"><i>' + (i + 1) + '</i>' + labels[c] + '</span>';
                }).join('<span class="rt-arrow">➜</span>') : '<span class="muted small">Click the departments in order: first, second ...</span>';
            }
            function save() {
                input.value = order.join(',');
                render();
                input.dispatchEvent(new Event('change', { bubbles: true }));
            }
            input.setRoute = function (text) {
                order = String(text || '').split(',').filter(function (c) { return labels[c] && true; })
                    .filter(function (c, i, all) { return all.indexOf(c) === i; });
                save();
            };
            order = String(input.value || '').split(',').filter(function (c) { return !!labels[c]; });
            input.type = 'hidden';
            input.parentNode.insertBefore(ui, input.nextSibling);
            render();
        });
    })();

    /* ---------- Cover job card Work order: Quick route fills it; Without print shows the fixed order ---------- */
    (function () {
        var box = document.getElementById('jcRoute'), input = document.getElementById('id_route'),
            quick = document.getElementById('jcRouteQuick'), colour = document.getElementById('id_print_colour');
        if (!box || !input) return;
        function sync() {               // the Quick route that matches the order now (blank if none)
            if (!quick) return;
            quick.value = Array.prototype.some.call(quick.options, function (o) { return o.value && o.value === input.value; })
                ? input.value : '';
        }
        if (quick) quick.addEventListener('change', function () { if (quick.value && input.setRoute) input.setRoute(quick.value); });
        input.addEventListener('change', sync);
        function apply() {
            var none = !!colour && colour.value === 'none';
            box.querySelector('[data-rt="edit"]').hidden = none;
            box.querySelector('[data-rt="fixed"]').hidden = !none;
        }
        if (colour) colour.addEventListener('change', apply);
        var typePick = document.getElementById('id_product_type'), typesEl = document.getElementById('jcRouteTypes');
        if (typePick && typesEl && box.hasAttribute('data-new')) {      // new card: the type's default work order
            var defaults = JSON.parse(typesEl.textContent || '{}');
            typePick.addEventListener('change', function () {
                if (defaults[typePick.value] && input.setRoute) input.setRoute(defaults[typePick.value]);
            });
        }
        apply();
        sync();
    })();

    /* ---------- Job card: Print colour = Without print -> no Plate / master (and so no Previous job card) ---------- */
    (function () {
        var type = document.getElementById('id_product_type'), colour = document.getElementById('id_print_colour'),
            plate = document.getElementById('id_plate_type');
        if (!type || !colour || !plate) return;
        var colourBox = colour.closest('.jc-pc') || colour;
        var plates = [plate, document.getElementById('id_plate_kind')].filter(Boolean);   // Plate / master, Plate kind
        function apply() {
            var noPlate = colour.value === 'none' && !colourBox.classList.contains('jc-off');
            plates.forEach(function (p) {
                (p.closest('.field') || p).hidden = noPlate;
                if (noPlate && p.value) {
                    p.value = '';
                    p.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });
        }
        type.addEventListener('change', function () { setTimeout(apply, 0); });   // after the layout is applied
        var kindSel = document.getElementById('id_job_kind');
        if (kindSel) kindSel.addEventListener('change', function () { setTimeout(apply, 0); });
        colour.addEventListener('change', apply);
        setTimeout(apply, 0);
    })();

    /* ---------- Job card: No. of plates / master = colours x sides, shown under Plate kind as it is picked
       (saved on the card the same way; the designer can change it) ---------- */
    (function () {
        var kind = document.getElementById('id_plate_kind'), colour = document.getElementById('id_print_colour'),
            sides = document.getElementById('id_sides');
        if (!kind || !colour) return;
        var field = kind.closest('.field') || kind.parentNode;
        var hint = document.createElement('small');
        hint.className = 'jc-plate-hint';
        field.appendChild(hint);
        var multi = parseInt(kind.getAttribute('data-mc-colours'), 10) || 4;
        var NEED = { single: 1, double: 2, multi: multi };
        function show() {
            var c = NEED[colour.value], s = sides && sides.value === 'double' ? 2 : 1;
            hint.hidden = !c;
            if (c) hint.textContent = 'Plates: ' + (c * s) + ' (' + c + ' colour × ' + s + ' side)';
        }
        colour.addEventListener('change', show);
        if (sides) sides.addEventListener('change', show);
        show();
    })();

    /* ---------- Master > Product types: Job card layout editor. ↑ ↓ order, a new name, Show tick; the hidden box
       keeps it as JSON {group: {title, rows: [{key, label, name, show, must}]}}. ---------- */
    (function () {
        document.querySelectorAll('input[data-jc-layout]').forEach(function (input) {
            var data;
            try { data = JSON.parse(input.value || '{}'); } catch (e) { data = {}; }
            var ui = document.createElement('div');
            ui.className = 'lay-edit';
            input.parentNode.insertBefore(ui, input.nextSibling);
            function save() { input.value = JSON.stringify(data); }
            function esc(t) { var d = document.createElement('div'); d.textContent = t; return d.innerHTML; }
            function render() {
                ui.innerHTML = '';
                Object.keys(data).forEach(function (group) {
                    var g = data[group], rows = g.rows || [];
                    var card = document.createElement('div');
                    card.className = 'lay-group';
                    card.innerHTML = '<div class="lay-title">' + esc(g.title || group) + '</div>';
                    var table = document.createElement('table');
                    table.className = 'lay-table';
                    table.innerHTML = '<thead><tr><th>#</th><th>Box</th><th>Name on the job card</th><th>Show</th><th>Order</th></tr></thead>';
                    var body = document.createElement('tbody');
                    rows.forEach(function (r, i) {
                        var tr = document.createElement('tr');
                        if (!r.show) tr.className = 'off';
                        tr.innerHTML = '<td class="lay-n">' + (i + 1) + '</td><td class="lay-box">' + esc(r.name) + '</td>' +
                            '<td><input type="text" maxlength="40" placeholder="' + esc(r.name) + '" value="' + esc(r.label || '') + '"></td>' +
                            '<td><label class="lay-show"><input type="checkbox"' + (r.show ? ' checked' : '') + (r.must ? ' disabled title="Always shown"' : '') + '> ' +
                            (r.must ? 'Always' : 'Show') + '</label></td>' +
                            '<td class="lay-move"><button type="button" class="btn btn-ghost btn-sm" data-up' + (i ? '' : ' disabled') + '>↑</button>' +
                            '<button type="button" class="btn btn-ghost btn-sm" data-down' + (i < rows.length - 1 ? '' : ' disabled') + '>↓</button></td>';
                        tr.querySelector('input[type=text]').addEventListener('input', function (e) { r.label = e.target.value; save(); });
                        tr.querySelector('input[type=checkbox]').addEventListener('change', function (e) {
                            r.show = e.target.checked; tr.classList.toggle('off', !r.show); save();
                        });
                        tr.querySelector('[data-up]').addEventListener('click', function () {
                            rows.splice(i - 1, 0, rows.splice(i, 1)[0]); save(); render();
                        });
                        tr.querySelector('[data-down]').addEventListener('click', function () {
                            rows.splice(i + 1, 0, rows.splice(i, 1)[0]); save(); render();
                        });
                        body.appendChild(tr);
                    });
                    table.appendChild(body);
                    card.appendChild(table);
                    ui.appendChild(card);
                });
            }
            render();
            save();
        });
    })();

    /* ---------- Job card Paper details: Material name -> its Size dropdown keeps only that item's sizes
       (one size: picked for you). Main row and "+ Add" rows. ---------- */
    (function () {
        var mapEl = document.getElementById('jcSizeMap'), form = document.getElementById('jobCardForm');
        if (!mapEl || !form) return;
        var map = JSON.parse(mapEl.textContent || '{}');
        function isJob(el) { return el && el.tagName === 'SELECT' && /(^|-)job$/.test(el.name); }
        function match(job, keep) {
            var row = job.closest('tr'), size = row && row.querySelector('select[name="size"], select[name$="-size"]');
            if (!size) return;
            var list = map[job.value] || [];
            Array.prototype.forEach.call(size.options, function (o) {
                o.hidden = !!(o.value && list.length && list.indexOf(o.value) === -1);
            });
            var before = size.value;
            if (size.value && size.selectedOptions[0] && size.selectedOptions[0].hidden && !keep) size.value = '';
            if (!size.value && list.length === 1 && !keep) size.value = list[0];
            if (size.value !== before) size.dispatchEvent(new Event('change', { bubbles: true }));
        }
        form.addEventListener('change', function (e) { if (isJob(e.target)) match(e.target, false); });
        form.querySelectorAll('select').forEach(function (s) { if (isJob(s)) match(s, true); });
    })();

    /* ---------- Job card layout (Master > Job card layout): per Product type + Job type (else the product type's
       All job types one), the order, names and Show / Hide of the header boxes and the Paper details columns.
       Hidden boxes stay in the form (class jc-off). ---------- */
    (function () {
        var mapEl = document.getElementById('jcLayout'), pick = document.getElementById('id_product_type');
        var head = document.querySelector('#jobCardForm .jc-head');
        if (!mapEl || !pick || !head) return;
        var map = JSON.parse(mapEl.textContent || '{}');
        function box(code) {                         // the header grid item holding this box
            var el = document.getElementById('id_' + code);
            while (el && el.parentElement !== head) el = el.parentElement;
            return el;
        }
        function rename(el, text) {                  // keep the red * of a required box
            if (!el) return;
            var star = el.querySelector('.req');
            el.textContent = text;
            if (star) { el.appendChild(document.createTextNode(' ')); el.appendChild(star); }
        }
        function applyRow(row, cols) {
            var cells = {};
            Array.prototype.forEach.call(row.children, function (c) {
                if (c.hasAttribute('data-jc-col')) cells[c.getAttribute('data-jc-col')] = c;
            });
            var anchor = row.querySelector('.jc-sno');
            cols.forEach(function (c) {
                var cell = cells[c[0]];
                if (!cell || !anchor) return;
                anchor.after(cell);
                anchor = cell;
                cell.classList.toggle('jc-off', !c[2]);
                if (cell.tagName === 'TH') rename(cell, c[1]);
            });
        }
        var kindPick = document.getElementById('id_job_kind');
        function current() {
            var k = kindPick ? kindPick.value : '';
            return (pick.value && (map[pick.value + ':' + k] || map[pick.value + ':'])) || map[''] || null;
        }
        function apply() {
            var lay = current();
            if (!lay) return;
            var anchor = box('job_kind') || box('product_type');
            (lay.header || []).forEach(function (h) {
                var el = box(h[0]);
                if (!el || !anchor) return;
                anchor.after(el);
                anchor = el;
                el.classList.toggle('jc-off', !h[2]);
                rename(el.querySelector('label[for="id_' + h[0] + '"]'), h[1]);
            });
            document.querySelectorAll('#jobCardForm .jc-table thead tr, #jcLines > tr').forEach(function (row) {
                applyRow(row, lay.cols || []);
            });
        }
        window.jcApplyRow = function (row) { var lay = current(); if (lay) applyRow(row, lay.cols || []); };
        pick.addEventListener('change', apply);
        if (kindPick) kindPick.addEventListener('change', apply);
        apply();
    })();

    /* ---------- Sheet pictures (Cover details, Cutting size): the full sheet, the sheet with the cut lines (ups
       pieces, cols across or worked out; unused part grey) and the pieces apart. Returns SVG strings. ---------- */
    function sheetPictures(ups, w, h, cols) {
        function svg(body) { return '<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">' + body + '</svg>'; }
        var sc = 84 / Math.max(w, h), W = w * sc, H = h * sc, X = (100 - W) / 2, Y = (100 - H) / 2;
        var sheet = '<rect x="' + X + '" y="' + Y + '" width="' + W + '" height="' + H + '" class="cv-sh"/>';
        var out = { paper: svg(sheet), size: svg(sheet), pieces: svg(''), svg: svg };
        if (!ups) return out;
        cols = Math.min(ups, cols || Math.max(1, Math.round(Math.sqrt(ups * w / h))));
        var rows = Math.ceil(ups / cols), cw = W / cols, ch = H / rows, lines = '', bits = '', i, r, c;
        for (i = ups; i < rows * cols; i++) {
            r = Math.floor(i / cols); c = i % cols;
            lines += '<rect x="' + (X + c * cw) + '" y="' + (Y + r * ch) + '" width="' + cw + '" height="' + ch + '" class="cv-waste"/>';
        }
        for (c = 1; c < cols; c++) lines += '<line x1="' + (X + c * cw) + '" y1="' + Y + '" x2="' + (X + c * cw) + '" y2="' + (Y + H) + '" class="cv-cut"/>';
        for (r = 1; r < rows; r++) lines += '<line x1="' + X + '" y1="' + (Y + r * ch) + '" x2="' + (X + W) + '" y2="' + (Y + r * ch) + '" class="cv-cut"/>';
        var gap = Math.min(cw, ch) * 0.18;
        for (i = 0; i < ups; i++) {
            r = Math.floor(i / cols); c = i % cols;
            bits += '<rect x="' + (X + c * cw + gap / 2) + '" y="' + (Y + r * ch + gap / 2) + '" width="' + (cw - gap) + '" height="' + (ch - gap) + '" rx="1" class="cv-pc"/>';
        }
        out.size = svg(sheet + lines);
        out.pieces = svg(bits);
        return out;
    }

    /* ---------- Job card Cutting size (Master > Cutting sizes): 1/8 -> full sheets to cut = copies / 8 ---------- */
    (function () {
        var box = document.getElementById('jcCutCalc'), mapEl = document.getElementById('jcCutMap'),
            size = document.getElementById('id_cut_size'), copies = document.getElementById('id_planned_qty');
        if (!box || !mapEl || !size) return;
        var map = JSON.parse(mapEl.textContent || '{}');
        function el(key) { return box.querySelector('[data-cv="' + key + '"]'); }
        function put(key, text) { var e = el(key); if (e) e.textContent = text; }
        function num(n) { return Number(n).toLocaleString('en-IN'); }
        function calc() {
            var s = map[size.value];
            el('hint').hidden = !!s;
            el('result').hidden = !s;
            if (!s) return;
            var ups = s[0], n = copies ? parseInt(String(copies.value).replace(/,/g, ''), 10) || 0 : 0;
            var p = sheetPictures(ups, 60, 90, s[1]);
            el('pic-paper').innerHTML = p.paper;
            el('pic-size').innerHTML = p.size;
            el('pic-pieces').innerHTML = p.pieces;
            put('ups', 'Cut into ' + ups);
            put('upsnote', size.options[size.selectedIndex].text + ' each');
            if (n > 0) {
                var sheets = Math.ceil(n / ups);
                put('sheets', num(sheets) + ' sheets');
                put('pieces', num(sheets * ups) + ' pieces');
                put('formula', num(n) + ' copies ÷ ' + ups + ' = ' + num(sheets) + ' sheets');
            } else {
                put('sheets', '—');
                put('pieces', '—');
                put('formula', 'type the No. of copies');
            }
        }
        size.addEventListener('change', calc);
        if (copies) copies.addEventListener('input', calc);
        calc();
    })();

    /* ---------- Cover job card: size + paper -> covers per sheet, sheets needed (copies / covers, rounded up),
       die size and cover stock (Master > Cover sizes / Cover papers) ---------- */
    (function () {
        var box = document.getElementById('jcCoverCalc'), mapEl = document.getElementById('jcCoverMap');
        if (!box || !mapEl) return;
        var map = JSON.parse(mapEl.textContent || '{}');
        var size = document.getElementById('id_cover_size'), paper = document.getElementById('id_cover_paper'),
            copies = document.getElementById('id_planned_qty');
        if (!size || !paper) return;
        function el(key) { return box.querySelector('[data-cv="' + key + '"]'); }
        function put(key, text) { var e = el(key); if (e) e.textContent = text; }
        function num(n) { return Number(n).toLocaleString('en-IN'); }
        function pic(key, body) { var e = el(key); if (e) e.innerHTML = body; }
        function draw(ups, kraft) {
            var p = sheetPictures(ups, kraft ? 91 : 58.5, kraft ? 117 : 91);
            pic('pic-paper', p.paper);
            pic('pic-size', p.size);
            pic('pic-pieces', p.pieces);
            // a cover blank: body with a flap on every side, folds dashed
            pic('pic-die', p.svg('<path class="cv-die" d="M30 14 H70 L74 26 H86 V74 H74 L70 86 H30 L26 74 H14 V26 H26 Z"/>' +
                '<path class="cv-fold" d="M26 26 H74 V74 H26 Z"/>'));
        }
        function calc() {
            var s = map.sizes[size.value], sheet = map.papers[paper.value];
            var picked = !!(s && sheet);
            el('hint').hidden = picked;
            el('result').hidden = !picked;
            if (!picked) return;
            var ups = s[sheet];
            var n = copies ? parseInt(String(copies.value).replace(/,/g, ''), 10) || 0 : 0;
            var sizeName = size.options[size.selectedIndex].text;
            draw(ups, sheet === 'kraft');
            put('sheet', map.sheets[sheet] || '—');
            put('ups', ups ? 'Cut into ' + ups : 'Not set');
            put('upsnote', ups ? sizeName + ' each' : 'Set it in Master > Cover sizes');
            if (ups && n > 0) {
                var sheets = Math.ceil(n / ups);
                put('sheets', num(sheets) + ' sheets');
                put('pieces', num(sheets * ups) + ' pieces');
                put('formula', num(sheets) + ' sheets × ' + ups);
            } else {
                put('sheets', '—');
                put('pieces', '—');
                put('formula', ups ? 'type the No. of copies' : 'covers per sheet not set');
            }
            put('die', s.die ? 'Die ' + s.die : 'Die not set');
            put('dienote', n > 0 ? num(n) + ' covers' : 'die size');
        }
        [size, paper].forEach(function (el) { el.addEventListener('change', calc); });
        if (copies) copies.addEventListener('input', calc);
        calc();
    })();

    /* ---------- Job card: "Previous job card" (the picked customer's earlier jobs) fills the form for a reprint ---------- */
    (function () {
        var box = document.getElementById('jcPrev'), pick = document.getElementById('id_customer');
        if (!box || !pick || !pick.form) return;
        var form = pick.form, sel = document.getElementById('jcPrevPick'), note = box.querySelector('.jc-prev-note');
        var cards = {}, asked = 0;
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
        function reset(text) {
            sel.innerHTML = '';
            sel.add(new Option(text, ''));
            sel.disabled = true;
            note.hidden = true;
        }
        function load() {
            var id = pick.value, mine = ++asked;
            if (!id) { reset('Pick the customer first'); return; }
            reset('Loading...');
            fetch(box.dataset.url.replace(/\/0\/jobs\/$/, '/' + id + '/jobs/'), { headers: { 'X-Requested-With': 'fetch' }, credentials: 'same-origin' })
                .then(function (r) { return r.ok ? r.json() : null; })
                .then(function (data) {
                    if (mine !== asked || !data) return;
                    all = data.cards;
                    fill();
                })
                .catch(function () { reset('Could not load the jobs'); });
        }
        // Only the customer's earlier cards of the Job type picked above (all of them while no Job type is picked)
        var kindPick = form.elements['job_kind'], all = [];
        function fill() {
            var kind = kindPick ? String(kindPick.value || '') : '', keep = sel.value;
            var list = all.filter(function (c) { return !kind || String(c.fill.job_kind || '') === kind; });
            cards = {};
            if (!list.length) {
                reset(all.length && kind ? 'No previous job of this job type' : 'No previous job');
                return;
            }
            sel.innerHTML = '';
            sel.add(new Option('- New job (no reprint) -', ''));
            list.forEach(function (c) {
                cards[c.pk] = c;
                sel.add(new Option(c.card_no + ' · ' + c.job + (c.size ? ' · ' + c.size : '') + ' · ' + c.date, c.pk));
            });
            sel.value = cards[keep] ? keep : '';
            if (!cards[keep]) note.hidden = true;
            sel.disabled = false;
        }
        if (kindPick) kindPick.addEventListener('change', function () { if (pick.value && all.length) fill(); });
        sel.addEventListener('change', function () {
            var c = cards[sel.value];
            note.hidden = !c;
            if (!c) return;
            // An old card without a Product type / Job type keeps the ones picked here (else the form would close)
            Object.keys(c.fill).forEach(function (name) {
                if (name === 'customer') return;
                if ((name === 'product_type' || name === 'job_kind') && !c.fill[name]) return;
                put(name, c.fill[name]);
            });
        });
        pick.addEventListener('change', load);
        if (pick.value) load();
        // Shown only when Plate = Existing plate (a reprint on the old plate)
        var plate = form.elements['plate_type'];
        function showBox() {
            var old = !!plate && plate.value === 'old';
            box.hidden = !old;
            if (!old && sel.value) { sel.value = ''; note.hidden = true; }
        }
        if (plate) plate.addEventListener('change', showBox);
        showBox();
    })();

    /* ---------- Job card: Materials needed starts with one row, "+ Add" adds the next ---------- */
    (function () {
        var table = document.getElementById('matTable'), tpl = document.getElementById('matRowTpl');
        var total = document.querySelector('[name="mat-TOTAL_FORMS"]');
        if (!table || !tpl || !total) return;
        var body = table.tBodies[0];
        function renumber() {
            Array.prototype.forEach.call(body.rows, function (r, i) { var c = r.querySelector('.jc-sno'); if (c) c.textContent = i + 1; });
        }
        table.addEventListener('click', function (e) {
            if (e.target.closest('[data-mat-add]')) {
                var i = parseInt(total.value, 10) || 0;
                body.insertAdjacentHTML('beforeend', tpl.innerHTML.replace(/__prefix__/g, String(i)).replace(/__n__/g, String(body.rows.length + 1)));
                total.value = i + 1;
                var row = body.rows[body.rows.length - 1];
                row.classList.add('jc-sec-in');
                var sel = row.querySelector('select');
                if (sel && typeof makeSearchable === 'function') {      // type to search, like the other dropdowns
                    makeSearchable(sel);
                    var trig = sel.parentNode.querySelector('.ss-trigger');
                    if (trig) trig.focus();
                } else if (sel) sel.focus();
                return;
            }
            var drop = e.target.closest('[data-mat-drop]');
            if (drop) {                     // a row added here: take it out (a missing form number is just skipped)
                drop.closest('tr').remove();
                renumber();
            }
        });
        renumber();
    })();

    /* ---------- Job card (new): "+ Add" in Paper details adds one more work row; each row is saved as its own
       job card for the same customer (so the Inward mapping screen maps each work on its own) ---------- */
    (function () {
        var body = document.getElementById('jcLines'), tpl = document.getElementById('lineRowTpl');
        var total = document.querySelector('[name="line-TOTAL_FORMS"]');
        if (!body || !tpl || !total) return;
        var money = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        function renumber() {
            Array.prototype.forEach.call(body.rows, function (r, i) {
                var c = r.querySelector('.jc-sno'), n = c && c.querySelector('span');
                (n || c).textContent = i + 1;
            });
        }
        function balance(row) {
            var out = row.querySelector('[data-line-balance]');
            if (!out) return;
            var v = function (k) { var el = row.querySelector('[name$="-' + k + '"]'); return el ? parseFloat(el.value) || 0 : 0; };
            out.textContent = '₹' + money.format(v('total_amount') - v('advance'));
        }
        function matchSections(row) {      // Paper size / Side cells follow the header (Product type settings)
            row.querySelectorAll('[data-jc-section]').forEach(function (c) {
                var th = document.querySelector('th[data-jc-section="' + c.getAttribute('data-jc-section') + '"]');
                c.hidden = !!(th && th.hidden);
            });
        }
        body.addEventListener('click', function (e) {
            if (e.target.closest('[data-line-add]')) {
                var i = parseInt(total.value, 10) || 0;
                body.insertAdjacentHTML('beforeend', tpl.innerHTML.replace(/__prefix__/g, String(i)).replace(/__n__/g, String(body.rows.length + 1)));
                total.value = i + 1;
                var row = body.rows[body.rows.length - 1];
                row.classList.add('jc-sec-in');
                matchSections(row);
                if (window.jcApplyRow) window.jcApplyRow(row);         // Product type layout: order / Show / Hide
                row.querySelectorAll('select:not([multiple])').forEach(function (sel) {
                    if (typeof makeSearchable === 'function') makeSearchable(sel);
                });
                var first = row.querySelector('.ss-trigger, select, input:not([type=hidden])');
                if (first) first.focus();
                return;
            }
            var drop = e.target.closest('[data-line-drop]');
            if (drop) {                     // an added row: take it out (a missing form number is just skipped)
                drop.closest('tr').remove();
                renumber();
            }
        });
        body.addEventListener('input', function (e) {
            var row = e.target.closest('tr.jc-line');
            if (row) balance(row);
        });
        Array.prototype.forEach.call(body.querySelectorAll('tr.jc-line'), function (row) { balance(row); matchSections(row); });
        document.getElementById('id_product_type') && document.getElementById('id_product_type').addEventListener('change', function () {
            setTimeout(function () { body.querySelectorAll('tr.jc-line').forEach(matchSections); }, 0);
        });
        renumber();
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
            var copies = v('copies'), waste = v('waste_pct') || 0;     // Total req = copies + wastage %
            if (copies > 0) {
                var sheets = Math.ceil(copies);
                qty.placeholder = String(sheets + (waste > 0 ? Math.ceil(sheets * waste / 100) : 0));
            } else {
                qty.placeholder = 'Auto';
            }
        }
        form.addEventListener('input', function (e) { var row = e.target.closest('.mr-row'); if (row) calc(row); });
        body.querySelectorAll('.mr-row').forEach(calc);
        function searchable(root) {        // type to search, like the other dropdowns
            if (typeof makeSearchable !== 'function') return;
            root.querySelectorAll('select:not([multiple])').forEach(function (s) { makeSearchable(s); });
        }
        searchable(form);
        var add = document.querySelector('[data-add-req]');
        if (add && tpl && total) add.addEventListener('click', function () {
            var i = parseInt(total.value, 10) || 0;
            var html = tpl.innerHTML.replace(/__prefix__/g, String(i)).replace(/__n__/g, String(body.rows.length + 1));
            body.insertAdjacentHTML('beforeend', html);
            total.value = i + 1;
            var row = body.rows[body.rows.length - 1];
            row.classList.add('jc-sec-in');
            var copies = row.querySelector('[name$="-copies"]');
            if (copies && !copies.value && form.dataset.copies) copies.value = form.dataset.copies;   // from the job card
            calc(row);
            searchable(row);
            var trig = row.querySelector('.ss-trigger, select');
            if (trig) trig.focus();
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

    /* ---------- Buttons with data-confirm-click ask first ---------- */
    document.addEventListener('click', function (e) {
        var b = e.target.closest && e.target.closest('[data-confirm-click]');
        if (b && !window.confirm(b.dataset.confirmClick)) e.preventDefault();
    }, true);

    /* ---------- Inward mapping: tick all, live sums, ticking a card fills the balance left ---------- */
    (function () {
        var form = document.getElementById('mapForm');
        if (!form) return;
        var num = function (v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; };
        var fmt = function (n) { return String(Math.round(n * 1000) / 1000); };
        var inwards = function () { return Array.prototype.slice.call(form.querySelectorAll('input[name="inwards"]')); };
        var cards = function () { return Array.prototype.slice.call(form.querySelectorAll('input[name="cards"]')); };
        var qtyOf = function (box) { return box.closest('tr').querySelector('.map-qty'); };
        var btn = form.querySelector('[data-map-btn]'), info = form.querySelector('[data-map-info]');
        function sums() {
            var bal = inwards().filter(function (b) { return b.checked; }).reduce(function (t, b) { return t + num(b.dataset.bal); }, 0);
            var want = cards().filter(function (b) { return b.checked; }).reduce(function (t, b) { return t + num(qtyOf(b).value); }, 0);
            form.querySelector('[data-map-bal]').textContent = fmt(bal);
            form.querySelector('[data-map-want]').textContent = fmt(want);
            var ok = bal > 0 && want > 0 && want <= bal;
            if (btn) btn.disabled = !ok;
            if (info) info.textContent = want > bal ? 'Map qty is more than the ticked balance.' : (ok ? 'Ready: click Map selected.' : 'Tick 1+ inward rows and 1+ job cards, then click Map selected.');
            return { bal: bal, want: want };
        }
        form.addEventListener('change', function (e) {
            var t = e.target;
            if (t.dataset.checkAll) {
                (t.dataset.checkAll === 'inwards' ? inwards() : cards()).forEach(function (b) { b.checked = t.checked; b.dispatchEvent(new Event('change', { bubbles: true })); });
            } else if (t.name === 'cards' && t.checked && !num(qtyOf(t).value)) {
                var s = sums(), left = s.bal - s.want;
                if (left > 0) qtyOf(t).value = fmt(left);
            } else if (t.name === 'cards' && !t.checked) {
                qtyOf(t).value = '';
            }
            sums();
        });
        form.addEventListener('input', function (e) {
            if (e.target.classList.contains('map-qty')) {
                var box = e.target.closest('tr').querySelector('input[name="cards"]');
                if (box) box.checked = num(e.target.value) > 0;
                sums();
            }
        });
        sums();
    })();

    /* ---------- Forms with data-confirm ask before they post (e.g. Undo an issue) ---------- */
    document.addEventListener('submit', function (e) {
        var f = e.target;
        if (f.matches && f.matches('form[data-confirm]') && !window.confirm(f.dataset.confirm)) e.preventDefault();
    });

})();

/* Page back button: go to the previous page of this site, else the dashboard (the link's href). */
(function () {
    var btn = document.querySelector('[data-page-back]');
    if (!btn) return;
    btn.addEventListener('click', function (e) {
        var ref = document.referrer;
        if (ref && ref.indexOf(location.origin) === 0 && ref !== location.href && history.length > 1) {
            e.preventDefault();
            history.back();
        }
    });
})();

/* Breadcrumb: the last crumb is the page's own title. */
(function () {
    var cur = document.querySelector('[data-crumb-cur]');
    var title = document.querySelector('.head-title .head-text');
    if (cur && title) cur.textContent = title.textContent.trim();
})();

/* List pages: the "+ New ..." create button moves up to the page bar, on the right. */
(function () {
    var slot = document.querySelector('[data-page-actions]');
    if (!slot) return;
    document.querySelectorAll('.panel').forEach(function (panel) {
        if (!panel.querySelector('[data-list-foot]')) return;   // only a list's own panel
        panel.querySelectorAll('.panel-head a.btn-accent').forEach(function (btn) {
            if (btn.textContent.trim().charAt(0) !== '+') return;
            var bar = btn.parentNode;
            slot.appendChild(btn);
            if (bar && bar !== panel.querySelector('.panel-head') && !bar.children.length) bar.remove();
        });
    });
})();

/* Job card: Cutting ticks sit beside the Cutting size; Needed by + Remarks sit in Binding's empty right side.
   Each block goes back to its own box when the box it moved to is hidden for the product type. */
(function () {
    var form = document.getElementById('jobCardForm');
    if (!form) return;
    var moves = [
        { item: form.querySelector('[data-jc-cut-ticks]'), slot: form.querySelector('[data-jc-cut-slot]'),
          home: form.querySelector('[data-jc-cut-home]'), host: form.querySelector('[data-jc-cutsize]') },
        { item: form.querySelector('[data-jc-due-home]'), slot: form.querySelector('[data-jc-due-slot]'),
          home: form.querySelector('.jc-foot'), host: form.querySelector('[data-jc-section="binding"]') }
    ].filter(function (m) { return m.item && m.slot && m.home && m.host; });
    if (!moves.length) return;
    var shown = function (el) { return !el.hidden && !el.closest('[hidden]'); };
    var place = function () {
        moves.forEach(function (m) {
            var there = shown(m.host) && (m.home.hasAttribute('data-jc-cut-home') ? !m.home.hidden : true);
            if (there && m.item.parentNode !== m.slot) m.slot.appendChild(m.item);
            if (!there && m.item.parentNode === m.slot) m.home.insertBefore(m.item, m.home.querySelector('.jc-buttons'));
            if (m.home.hasAttribute('data-jc-cut-home')) m.home.classList.toggle('jc-moved-out', there);
            m.slot.classList.toggle('jc-slot-on', there);
        });
    };
    // Cutting size is only for cutting before printing: shown while "Before printing" is ticked
    var calc = document.getElementById('jcCutCalc');
    var before = form.querySelector('input[name="cut_before"]');
    var cutSel = form.querySelector('select[name="cut_size"]');
    var pre = function () {
        if (!calc || !before) return;
        var inSlot = moves[0] && moves[0].item.parentNode === moves[0].slot;
        var off = inSlot && !before.checked;
        calc.classList.toggle('jc-no-pre', off);
        if (off && cutSel && cutSel.value) {
            cutSel.value = '';
            cutSel.dispatchEvent(new Event('change', { bubbles: true }));
        }
    };
    if (before) before.addEventListener('change', pre);
    var placed = place;
    place = function () { placed(); pre(); };
    var watch = new MutationObserver(place);
    moves.forEach(function (m) {
        [m.host, m.home, m.host.parentNode].forEach(function (el) { watch.observe(el, { attributes: true, attributeFilter: ['hidden'] }); });
    });
    place();
})();

/* Job card copy cards: click a card to tick that copy (1st, 2nd ...); a ticked copy shows its colour dropdown
   (White to start), unticking clears it. The dot shows the colour picked. */
(function () {
    var COLOURS = { white: '#ffffff', pink: '#f9a8d4', yellow: '#fde047', green: '#86efac', blue: '#93c5fd',
                    orange: '#fdba74', brown: '#c8a27a' };
    document.querySelectorAll('[data-copy-card]').forEach(function (card) {
        var dot = card.querySelector('[data-copy-dot]'), sel = card.querySelector('select');
        if (!sel) return;
        card.tabIndex = 0;
        card.setAttribute('role', 'checkbox');
        var paint = function () {
            var on = card.classList.contains('on');
            var c = COLOURS[(sel.value || '').trim().toLowerCase()];
            dot.style.background = on && c ? c : '';
            card.setAttribute('aria-checked', on ? 'true' : 'false');
        };
        var set = function (on) {
            card.classList.toggle('on', on);
            if (on && !sel.value) sel.value = sel.options[1] ? sel.options[1].value : '';
            if (!on) sel.value = '';
            sel.dispatchEvent(new Event('change', { bubbles: true }));
        };
        card.classList.toggle('on', !!sel.value);
        card.addEventListener('click', function (e) {
            if (e.target.closest('.jc-copy-colour')) return;      // using the dropdown
            set(!card.classList.contains('on'));
        });
        card.addEventListener('keydown', function (e) {
            if ((e.key === ' ' || e.key === 'Enter') && e.target === card) { e.preventDefault(); set(!card.classList.contains('on')); }
        });
        sel.addEventListener('change', paint);
        paint();
    });
})();

/* Master > Job card layout: picking the Product type or Job type opens its layout (a new Product type starts on
   All job types). */
(function () {
    var form = document.getElementById('jlPick');
    if (!form) return;
    var type = document.getElementById('jlType'), kind = document.getElementById('jlKind');
    type.addEventListener('change', function () { if (kind) kind.value = ''; form.submit(); });
    if (kind) kind.addEventListener('change', function () { form.submit(); });
})();
