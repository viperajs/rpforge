(function () {
    'use strict';
    var resourceName = (typeof GetParentResourceName === 'function') ? GetParentResourceName() : 'rp_personal_locker';

    var state = {
        open: false,
        closing: false,
        mode: null,
        busy: false,
        maxLength: 300,
        lockoutUntil: 0,
        sessionUntil: 0
    };

    var generation = 0;
    var tickTimer = null;
    var closeFallback = null;

    var wrapper = document.getElementById('wrapper');
    var panel = document.getElementById('panel');
    var titleEl = document.getElementById('title');
    var messageEl = document.getElementById('message');
    var views = {
        create: document.getElementById('view-create'),
        unlock: document.getElementById('view-unlock'),
        note: document.getElementById('view-note')
    };
    var createPin = document.getElementById('create-pin');
    var createPinConfirm = document.getElementById('create-pin-confirm');
    var createBtn = document.getElementById('create-btn');
    var unlockPin = document.getElementById('unlock-pin');
    var unlockBtn = document.getElementById('unlock-btn');
    var lockoutEl = document.getElementById('lockout');
    var noteEl = document.getElementById('note');
    var counterEl = document.getElementById('counter');
    var sessionEl = document.getElementById('session');
    var saveBtn = document.getElementById('save-btn');
    var closeBtn = document.getElementById('close-btn');

    function post(name, data) {
        return fetch('https://' + resourceName + '/' + name, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json; charset=UTF-8' },
            body: JSON.stringify(data || {})
        }).then(function (resp) {
            return resp.json();
        });
    }

    function showMessage(text, kind) {
        if (!text) {
            messageEl.textContent = '';
            messageEl.className = 'msg hidden';
            return;
        }
        messageEl.classList.add('hidden');
        messageEl.textContent = text;
        void messageEl.offsetWidth;
        messageEl.className = 'msg ' + (kind || 'info');
    }

    function setBusy(busy) {
        state.busy = !!busy;
        createBtn.disabled = state.busy;
        saveBtn.disabled = state.busy;
        unlockBtn.disabled = state.busy || (state.lockoutUntil > Date.now());
    }

    function updateCounter() {
        counterEl.textContent = noteEl.value.length + ' / ' + state.maxLength;
    }

    function replayStagger(view) {
        if (!view) {
            return;
        }
        view.classList.remove('stagger');
        void view.offsetWidth;
        view.classList.add('stagger');
    }

    function setMode(mode) {
        if (!Object.prototype.hasOwnProperty.call(views, mode)) { mode = 'create'; }
        state.mode = mode;
        views.create.classList.toggle('hidden', mode !== 'create');
        views.unlock.classList.toggle('hidden', mode !== 'unlock');
        views.note.classList.toggle('hidden', mode !== 'note');
        if (mode !== 'note') {
            state.sessionUntil = 0;
            sessionEl.textContent = '';
            noteEl.value = '';
        }
        if (mode !== 'create') {
            createPin.value = '';
            createPinConfirm.value = '';
        }
        if (mode !== 'unlock') {
            unlockPin.value = '';
        }
        replayStagger(views[mode]);
        updateCounter();
    }

    function tick() {
        var nowMs = Date.now();

        if (state.lockoutUntil > nowMs) {
            var remaining = Math.ceil((state.lockoutUntil - nowMs) / 1000);
            lockoutEl.classList.remove('hidden');
            lockoutEl.textContent = 'Locked for ' + remaining + 's after too many failed attempts.';
            unlockBtn.disabled = true;
            unlockPin.disabled = true;
        } else {
            if (state.lockoutUntil !== 0) {
                state.lockoutUntil = 0;
                showMessage('Lockout ended. You may try again.', 'info');
            }
            lockoutEl.classList.add('hidden');
            lockoutEl.textContent = '';
            unlockPin.disabled = false;
            unlockBtn.disabled = state.busy;
        }

        if (state.mode === 'note' && state.sessionUntil > 0) {
            if (state.sessionUntil > nowMs) {
                sessionEl.textContent = 'Session: ' + Math.ceil((state.sessionUntil - nowMs) / 1000) + 's';
            } else {
                state.sessionUntil = 0;
                setMode('unlock');
                showMessage('Editing session expired. Unlock again to continue.', 'error');
            }
        }
    }

    function startTicker() {
        if (tickTimer === null) {
            tickTimer = setInterval(tick, 500);
        }
    }

    function stopTicker() {
        if (tickTimer !== null) {
            clearInterval(tickTimer);
            tickTimer = null;
        }
    }

    function clearCloseFallback() {
        if (closeFallback !== null) {
            clearTimeout(closeFallback);
            closeFallback = null;
        }
    }

    function hidePanel() {
        generation++;
        state.open = false;
        state.closing = false;
        state.mode = null;
        state.lockoutUntil = 0;
        state.sessionUntil = 0;
        stopTicker();
        clearCloseFallback();
        setBusy(false);
        panel.classList.remove('anim-out');
        wrapper.classList.add('hidden');
        createPin.value = '';
        createPinConfirm.value = '';
        unlockPin.value = '';
        unlockPin.disabled = false;
        noteEl.value = '';
        showMessage('');
    }

    function openPanel(data) {
        generation++;
        clearCloseFallback();
        state.open = true;
        state.closing = false;
        state.maxLength = (typeof data.maxLength === 'number' && data.maxLength > 0) ? data.maxLength : 300;
        noteEl.setAttribute('maxlength', String(state.maxLength));
        titleEl.textContent = (typeof data.label === 'string' && data.label) ? data.label : 'Personal Locker';
        showMessage('');
        setBusy(false);

        var lockout = (typeof data.lockout === 'number' && data.lockout > 0) ? data.lockout : 0;
        state.lockoutUntil = lockout > 0 ? Date.now() + (lockout * 1000) : 0;

        var mode = Object.prototype.hasOwnProperty.call(views, data.mode) ? data.mode : 'create';
        if (lockout > 0) {
            mode = 'unlock';
        }
        setMode(mode);

        if (mode === 'note') {
            noteEl.value = (typeof data.note === 'string') ? data.note : '';
            var session = (typeof data.session === 'number' && data.session > 0) ? data.session : 60;
            state.sessionUntil = Date.now() + (session * 1000);
            updateCounter();
        }

        panel.classList.remove('anim-out');
        wrapper.classList.remove('hidden');
        panel.style.animation = 'none';
        void panel.offsetWidth;
        panel.style.animation = '';
        startTicker();
        tick();
    }

    function applyRefusal(res) {
        if (typeof res.lockout === 'number' && res.lockout > 0) {
            state.lockoutUntil = Date.now() + (res.lockout * 1000);
            setMode('unlock');
        } else if (res.expired) {
            setMode('unlock');
        } else if (res.mode === 'create' || res.mode === 'unlock') {
            setMode(res.mode);
        }
        var text = (typeof res.message === 'string' && res.message) ? res.message : 'The locker refused the request.';
        if (typeof res.attemptsLeft === 'number') {
            text = text + ' ' + res.attemptsLeft + ' attempt(s) left.';
        }
        showMessage(text, 'error');
        tick();
    }

    function handleAccess(res) {
        setBusy(false);
        if (!res || typeof res !== 'object') {
            showMessage('No response from the locker.', 'error');
            return;
        }
        if (!res.ok) {
            applyRefusal(res);
            return;
        }
        setMode('note');
        noteEl.value = (typeof res.note === 'string') ? res.note : '';
        var session = (typeof res.session === 'number' && res.session > 0) ? res.session : 60;
        state.sessionUntil = Date.now() + (session * 1000);
        updateCounter();
        showMessage((typeof res.message === 'string' && res.message) ? res.message : 'Locker unlocked.', 'ok');
        tick();
    }

    function handleSave(res) {
        setBusy(false);
        if (!res || typeof res !== 'object') {
            showMessage('No response from the locker.', 'error');
            return;
        }
        if (!res.ok) {
            applyRefusal(res);
            return;
        }
        if (typeof res.note === 'string') {
            noteEl.value = res.note;
            updateCounter();
        }
        showMessage((typeof res.message === 'string' && res.message) ? res.message : 'Note saved.', 'ok');
    }

    function currentResponse(handler) {
        var expected = generation;
        return function (response) {
            if (!state.open || state.closing || generation !== expected) { return; }
            handler(response);
        };
    }

    function requestFailed() {
        setBusy(false);
        showMessage('Request failed. Try again.', 'error');
    }

    function submitCreate() {
        if (!state.open || state.closing || state.busy || state.mode !== 'create') {
            return;
        }
        var pin = createPin.value.trim();
        var confirmPin = createPinConfirm.value.trim();
        if (!/^\d{4}$/.test(pin)) {
            showMessage('PIN must be exactly 4 digits.', 'error');
            return;
        }
        if (pin !== confirmPin) {
            showMessage('The two PINs do not match.', 'error');
            return;
        }
        setBusy(true);
        showMessage('Creating PIN...', 'info');
        post('createPin', { pin: pin }).then(currentResponse(handleAccess)).catch(currentResponse(requestFailed));
    }

    function submitUnlock() {
        if (!state.open || state.closing || state.busy || state.mode !== 'unlock') {
            return;
        }
        if (state.lockoutUntil > Date.now()) {
            return;
        }
        var pin = unlockPin.value.trim();
        if (!/^\d{4}$/.test(pin)) {
            showMessage('PIN must be exactly 4 digits.', 'error');
            return;
        }
        setBusy(true);
        showMessage('Checking PIN...', 'info');
        post('unlock', { pin: pin }).then(currentResponse(function (res) {
            unlockPin.value = '';
            handleAccess(res);
        })).catch(currentResponse(function () {
            unlockPin.value = '';
            requestFailed();
        }));
    }

    function submitSave() {
        if (!state.open || state.closing || state.busy || state.mode !== 'note') {
            return;
        }
        var text = noteEl.value;
        if (text.length > state.maxLength) {
            showMessage('Note may not exceed ' + state.maxLength + ' characters.', 'error');
            return;
        }
        setBusy(true);
        showMessage('Saving...', 'info');
        post('saveNote', { note: text }).then(currentResponse(handleSave)).catch(currentResponse(requestFailed));
    }

    // Focus is released by the Lua side once this notification arrives, so it
    // must fire exactly once per close (animation end or timeout fallback).
    function finalizeClose() {
        if (!state.closing) {
            return;
        }
        hidePanel();
        post('close', {}).catch(function () {});
    }

    function closePanel() {
        if (!state.open || state.closing) {
            return;
        }
        state.closing = true;
        setBusy(true);
        stopTicker();
        panel.classList.add('anim-out');
        clearCloseFallback();
        closeFallback = setTimeout(finalizeClose, 400);
    }

    panel.addEventListener('animationend', function (event) {
        if (event.target !== panel) {
            return;
        }
        if (event.animationName !== 'lockerPanelOut') {
            return;
        }
        finalizeClose();
    });

    createBtn.addEventListener('click', submitCreate);
    unlockBtn.addEventListener('click', submitUnlock);
    saveBtn.addEventListener('click', submitSave);
    closeBtn.addEventListener('click', closePanel);

    noteEl.addEventListener('input', updateCounter);

    createPin.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') {
            event.preventDefault();
            createPinConfirm.focus();
        }
    });

    createPinConfirm.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') {
            event.preventDefault();
            submitCreate();
        }
    });

    unlockPin.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') {
            event.preventDefault();
            submitUnlock();
        }
    });

    window.addEventListener('message', function (event) {
        var data = event.data;
        if (!data || typeof data !== 'object' || typeof data.action !== 'string') {
            return;
        }
        if (data.action === 'open') {
            openPanel(data);
        } else if (data.action === 'close') {
            hidePanel();
        }
    });

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
            closePanel();
        }
    });

    hidePanel();
    post('uiReady', {}).catch(function () {});
})();
