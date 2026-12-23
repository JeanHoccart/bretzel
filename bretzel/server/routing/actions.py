"""``POST /_bretzel/action/{action_id}`` — the event-dispatch endpoint.

HTMX POSTs here every time a component's ``hx-post`` fires (V3 wire —
no custom dispatcher). The flow :

1. Verify the HMAC signature (``X-Bz-Sig`` header, forwarded by the
   runtime bridge from the element's ``data-bz-sig`` stamp).
2. Decode the ``_args`` form field (baked into ``hx-vals`` at render
   time): the ``functools.partial`` bound args, and the control's own
   field.
3. Resolve the callable through ``sys.modules``.
4. Inject signature-typed args (any keyword that matches a key in the
   form data — client-state fields were already split off by the
   render-context middleware). A ``ServerState`` parameter takes only
   the fields the page rendered for this request (``writable_fields``).
5. Run the handler ; if it returns an awaitable, ``await`` it.
6. Drain any refreshable handles the handler queued, render the
   partial response (OOB fragments + ``<bz-patch>`` delta).

State commit happens at end-of-request so the partial response
already shows the post-handler view.

"""

from __future__ import annotations

import functools
import inspect
import logging
import time
import typing
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from starlette.background import BackgroundTasks
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response

from bretzel.core import EventPayload, call_without_blocking
from bretzel.render.context import current_context
from bretzel.render.decorators.refreshable import broadcast_changes, enqueue_readers
from bretzel.render.partials import drain_refresh_queue
from bretzel.runtime.envelope import error_envelope
from bretzel.runtime.protocol import (
    HEADER_BZ_SIG,
    HEADER_BZ_TS,
    HEADER_PROTOCOL,
    PROTOCOL_VERSION,
    ROUTE_ACTION,
)
from bretzel.runtime.version import check_compat
from bretzel.server.decorators.background import bind_background_tasks
from bretzel.server.errors import AuthRequiredError, BretzelError
from bretzel.server.handlers import (
    HandlerResolutionError,
    UnsealedActionError,
    UploadRefusedError,
    check_uploads,
    decode_args,
    form_token,
    posted_messages,
    resolve_handler,
    verify_action,
    writable_fields,
)
from bretzel.server.idempotency import idempotency_key, idempotent_ttl
from bretzel.state._wire_name import (
    DEFAULT_KEY,
    lookup,
    split_wire_name,
    state_view,
    wire_name,
)
from bretzel.state.fields.descriptor import coerce_form_value
from bretzel.state.registry import use_registry
from bretzel.state.scopes.client import rendering_scope
from bretzel.state.scopes.server import ServerState
from bretzel.state.submission import write_submission

if TYPE_CHECKING:
    from fastapi import FastAPI

    from bretzel.render.types import BretzelApp

_log = logging.getLogger("bretzel.server.actions")


def register_action_route(fastapi: FastAPI, bretzel_app: BretzelApp) -> None:
    """Wire the single ``POST /_bretzel/action/{action_id:path}`` route."""

    @fastapi.post(
        ROUTE_ACTION + "/{action_id:path}",
        include_in_schema=False,
    )
    async def _invoke_action(action_id: str, request: Request) -> Response:
        return await _dispatch(bretzel_app, action_id, request)


# ───────────────────────────────────────────────────────────────────────────
# Internals
# ───────────────────────────────────────────────────────────────────────────


async def _dispatch(
    bretzel_app: BretzelApp,
    action_id: str,
    request: Request,
) -> Response:
    ctx = current_context()
    # V3 wire : the args blob rides as a regular form field (emitted
    # via ``hx-vals`` at render time) ; the signature rides as the
    # ``X-Bz-Sig`` header (forwarded by the bridge from the element's
    # ``data-bz-sig`` stamp).
    args_blob = str((ctx.form_data or {}).get("_args", ""))
    signature = request.headers.get(HEADER_BZ_SIG, "")
    ts = request.headers.get(HEADER_BZ_TS, "")

    # Protocol compatibility. The bridge sends ``X-Bretzel-Protocol`` on
    # every action POST. The real case: after a deployment, a tab left
    # open keeps its cached ``runtime.js`` and POSTs to a server of a
    # different major. Without this check, it breaks with no message.
    #
    # We refuse ONLY on a present and different major: an absent header
    # (old client, forged request, test) falls into the HMAC path below,
    # which is the real security barrier. This check serves READABILITY,
    # not safety.
    client_protocol = request.headers.get(HEADER_PROTOCOL, "")
    if client_protocol and not check_compat(client_protocol):
        return HTMLResponse(
            content=error_envelope(
                "reload",
                f"Runtime protocol {client_protocol} incompatible with server "
                f"{PROTOCOL_VERSION} — reloading to pull a current runtime.js.",
            ),
            status_code=409,
        )

    action_key = bretzel_app.config._action_key  # type: ignore[attr-defined]
    if not verify_action(action_key, action_id, args_blob, signature, ts=ts,
                         session_id=ctx.session_id):
        # 403 not 404 — explicit "we know you tried, you can't". Body is a
        # ``_error: reload`` envelope : a bad sig is almost always a stale /
        # rotated page token (a login rotates the session), and
        # re-rendering mints a fresh one — so the bridge reloads instead
        # of dead-ending on a generic toast.
        return HTMLResponse(
            content=error_envelope("reload", "Invalid action signature."),
            status_code=403,
        )

    # B — captured-request validity window. Opt-in via ``action_max_age``
    # (seconds) ; ``None`` keeps the pre-v2 "valid forever" behaviour. The
    # ts is part of the signed payload (verified above), so a client can't
    # forge a fresh one.
    max_age = getattr(bretzel_app.config, "action_max_age", None)
    if max_age is not None and ts:
        try:
            stale = int(time.time()) - int(ts) > max_age
        except ValueError:
            stale = True  # unparseable ts → treat as stale
        if stale:
            # Same ``_error: reload`` envelope as a bad sig → the bridge
            # reloads the page, which re-renders every action with a fresh ts.
            return HTMLResponse(
                content=error_envelope("reload", "Action expired — reload."),
                status_code=403,
            )

    # The page's states have expired (a tab idle past their hour): the
    # click would act on a selection reset to zero, in silence. Reload
    # instead — the envelope of a stale signature.
    if ctx.state_registry is not None and await ctx.state_registry.page_expired():
        return HTMLResponse(
            content=error_envelope(
                "reload", "This page has been idle too long — reloading it."),
            status_code=409,
        )

    try:
        handler = resolve_handler(action_id)
    except HandlerResolutionError:
        # Don't leak the underlying message to the client — a 404 is
        # what the runtime expects for "this id doesn't exist".
        return HTMLResponse(content="Unknown action.", status_code=404)

    bound_args, bound_kwargs = decode_args(args_blob)
    token = form_token(ctx.form_data or {}, action_key, session_id=ctx.session_id,
                       action_id=action_id)
    fields = writable_fields(args_blob, token)

    # C — @idempotent : collapse a double-submit of one rendered button.
    # The claim is the "in progress" mark a simultaneous second click
    # meets; a run that fails or is refused gives it back, so a retry of
    # the same button runs (cf. ``server/idempotency.py``).
    ttl = idempotent_ttl(handler)
    store = getattr(bretzel_app, "idempotency_store", None)
    run = functools.partial(_run, bretzel_app, ctx, request, action_id, handler,
                            bound_args, bound_kwargs, fields, token, args_blob)
    if ttl is None or not ts or store is None:
        return await run()
    key = idempotency_key(ctx.user_id, action_id, args_blob, ts,
                          session_id=ctx.session_id, posted=ctx.form_data or {})
    if not await store.claim(key, ttl):
        return HTMLResponse(status_code=204)
    went_through = False
    try:
        response = await run()
        went_through = response.status_code < 400
    finally:  # an exception, a refusal, a client gone: the retry must run
        if not went_through:
            await store.release(key)
    return response


async def _run(
    bretzel_app: BretzelApp,
    ctx: Any,
    request: Request,
    action_id: str,
    handler: Callable[..., Any],
    bound_args: list[Any],
    bound_kwargs: dict[str, Any],
    fields: frozenset[str] | None,
    token: dict[str, Any] | None,
    args_blob: str = "",
) -> Response:
    """Run a verified action's handler and answer with what it changed."""
    # Bind the per-request registry so ``MyState()`` inside handlers
    # hits the cache + sync hydrate path. The rendering scope flips
    # the flag that turns ClientState reads into ``ClientBinding``s
    # during the refresh re-render.
    registry_cm = (
        use_registry(ctx.state_registry)
        if ctx.state_registry is not None
        else nullcontext()
    )

    # Per-request background queue : handlers call ``task.schedule(...)``
    # which appends here ; attached to the response below so Starlette
    # drains it AFTER the body ships (fire-and-forget after-response).
    bg = BackgroundTasks()
    # Signals to the other tabs wait for the commit below.
    ctx.deferred_broadcasts = []

    try:
        # An UNREADABLE form is not an empty form. Running the handler
        # here means making it write blank fields into the state: the
        # failure then does not read as a failure, but as input — and it
        # is irreversible.
        if ctx.form_error:
            raise BretzelError(
                f"The action was not executed: {ctx.form_error} Nothing "
                f"was written to the state — a handler running on an "
                f"unreadable form would erase the fields it believes it is "
                f"receiving."
            )
        check_uploads(ctx.form_data or {}, token)
        with registry_cm, bind_background_tasks(bg):
            # Arg injection runs INSIDE the registry context so a
            # ``form: MyState`` parameter can resolve + hydrate the bound
            # state from the submission (registry-cached instance).
            # Handler runs OUTSIDE ``rendering_scope`` — ClientState
            # field reads must return real values here so the body can
            # do ``state.count += 1`` arithmetic. The rendering scope
            # only kicks in during the refreshable re-render below
            # (where ``ClientState.count`` should yield a binding the
            # runtime can patch).
            # Offloaded when synchronous — the COMMON case here (cf.
            # ``core/invoke``): a ``def`` calling a blocking database
            # would freeze the worker's loop, and with it every other
            # user's requests.
            messages = posted_messages(args_blob, ctx.form_data or {})
            if messages is not None:
                await _deliver_messages(handler, request, bound_args, bound_kwargs,
                                        fields, messages)
            else:
                args, kwargs = await _inject_signature_args(
                    handler, request, bound_args, bound_kwargs, fields
                )
                await call_without_blocking(handler, *args, **kwargs)

            # Detect state mutations — including in-place list/dict ops the
            # descriptor never sees — BEFORE the drain, then enqueue every
            # zone that read a changed field (the automatic
            # refresh). Also flips ``_dirty`` so ``commit``
            # persists in-place mutations. Runs outside ``rendering_scope``
            # (raw values) and before ``drain_refresh_queue``.
            if ctx.state_registry is not None:
                ctx.state_registry.diff_and_notify()
                # The field NAMES, not only the classes: a component
                # can then skip re-emitting a region the change cannot
                # have touched. Empty elsewhere (full page, SSE refetch),
                # so the default is "re-render everything" — the safe
                # side.
                ctx.changed_fields = dict(ctx.state_registry.changed_fields)
                # A field declared ``URL = {…}`` has moved → the
                # displayed address must follow, otherwise the view stays
                # unreachable on return and on sharing. The content
                # arrives through the swap below: this header ONLY
                # renames.
                #
                # The test is narrow — "an ADDRESSABLE field", not "a
                # state changed". Paginating a table whose sort alone is
                # declared pushes nothing: otherwise every click would
                # stack an identical entry, and leaving the page would
                # take ten backs.
                _push_addressable_url(request, ctx)
                enqueue_readers(ctx, ctx.changed_fields)
                # The other tabs showing a shared state that changed get an
                # SSE signal to refetch, as far as its scope allows. The
                # acting tab already has the local OOB swap from
                # enqueue_readers.
                broadcast_changes(ctx, ctx.changed_fields)

            # ── Drain refreshable / client-state delta into the response ────
            with rendering_scope():
                render_result = await drain_refresh_queue(bretzel_app, ctx)

            # Persist any dirty server-state mutated by the handler.
            if ctx.state_registry is not None:
                await ctx.state_registry.commit()
            # Only now may the other tabs ask again: they read the store.
            for send in ctx.deferred_broadcasts:
                send()
    except UploadRefusedError as exc:
        return HTMLResponse(content=str(exc), status_code=400)
    except UnsealedActionError as exc:
        # Same envelope as a stale signature: re-rendering seals it.
        return HTMLResponse(content=error_envelope("reload", str(exc)), status_code=409)
    except AuthRequiredError:
        # Caught HERE rather than left to the app-level 401 handler
        # (``routing/errors.py``) on purpose : this response is swapped
        # into the DOM by the bridge, so it must be a bare body — the
        # rendered 401 *page* the handler produces would land inside the
        # button that triggered the action. Same status, different wire
        # shape ; the page path keeps the real error page.
        return HTMLResponse(content="Authentication required.", status_code=401)
    except BretzelError as exc:
        # The rule of a page (``routing/errors.py``): the message is for
        # the developer — always logged, shown only with ``expose_errors``.
        # It can name a file, a table, an invariant of the app.
        _log.error("Action %s failed: %s", action_id, exc)
        expose = bool(getattr(bretzel_app.config, "expose_errors", False))
        return HTMLResponse(
            content=str(exc) if expose else "The action failed.", status_code=500
        )
    if render_result is None:
        # Nothing to refresh, no client-state changed → empty 204
        # so HTMX knows there's no swap to apply. Scheduled background
        # tasks (if any) still ride along on the response.
        return Response(status_code=204, background=bg)

    return HTMLResponse(
        content=render_result.body,
        status_code=render_result.status_code,
        background=bg,
    )


@functools.cache
def _cached_signature(handler: Callable[..., Any]) -> inspect.Signature:
    """Memoised :func:`inspect.signature` for action handlers.

    ``inspect.signature`` walks ``__wrapped__`` / annotation strings on
    each call ; on the dispatch hot path that's wasted work because
    handlers don't mutate. Caching by handler identity (functions are
    hashable by ``id``) eliminates a measurable cold-path cost on the
    first action POST.
    """
    return inspect.signature(handler)


@functools.cache
def _state_params(handler: Callable[..., Any]) -> dict[str, type]:
    """Map each handler parameter annotated with a ``ServerState`` subclass
    to that class.

    Resolved once per handler — annotations may be PEP-563 strings under
    ``from __future__ import annotations``, so we go through
    :func:`typing.get_type_hints` rather than reading the raw signature.
    Returns an empty mapping when the hints can't be resolved : the handler
    then behaves exactly as before (plain form-field injection only).
    """
    try:
        hints = typing.get_type_hints(handler)
    except Exception:
        return {}
    return {
        name: ann
        for name, ann in hints.items()
        if name != "return"
        and isinstance(ann, type)
        and issubclass(ann, ServerState)
    }


@functools.cache
def _plain_hints(handler: Callable[..., Any]) -> dict[str, Any]:
    """The resolved annotations of ``handler``, for the parameters that
    take a form field as it is (``def reached(step: int)``): the value is
    coerced to the declared type, like a state field's. Empty when the
    hints cannot be resolved — the value then passes through unchanged.
    """
    try:
        hints = typing.get_type_hints(handler)
    except Exception:
        return {}
    hints.pop("return", None)
    return hints


@functools.cache
def _payload_params(handler: Callable[..., Any]) -> dict[str, type]:
    """Map each handler parameter annotated with an :class:`EventPayload`.

    The third injection shape, next to plain form fields and
    ``ServerState``. A payload is produced by the **runtime** — a drag
    reports which item moved and where — and rides as one JSON blob in the
    single hidden field named by the class's ``WIRE_FIELD``.

    Deliberately keyed on the base class, never on a concrete one : this
    dispatch path must not learn the vocabulary of any component. A future
    payload (a resize's dimensions, a canvas stroke) subclasses
    ``EventPayload`` and is injected without touching this file.
    """
    try:
        hints = typing.get_type_hints(handler)
    except Exception:
        return {}
    return {
        name: ann
        for name, ann in hints.items()
        if name != "return"
        and isinstance(ann, type)
        and issubclass(ann, EventPayload)
        and ann is not EventPayload
    }


def _writable(
    handler: Callable[..., Any],
    state_cls: type[ServerState],
    form_data: dict[str, Any],
    fields: frozenset[str] | None,
) -> dict[str, Any]:
    """``{field: value}`` of ``state_cls`` this request may write
    (:func:`~bretzel.server.handlers.writable_fields`).

    A field travels under its wire name (``Delivery.mode``) or, from a
    control the app named itself, under the bare field name — the signed
    list holds whichever the control rendered (``state/_wire_name.py``).

    A declared field outside the list was added by the client — dropped,
    and said once. A request with no list at all comes from a page older
    than the server: :class:`UnsealedActionError`, it reloads rather than
    drop what the user typed.
    """
    view = state_view(form_data, state_cls)
    if view and fields is None:
        raise UnsealedActionError(
            "This page was rendered before its form fields were signed — "
            "reloading to sign them."
        )
    refused = {
        name for name in view
        if name not in fields
        and wire_name(state_cls.__name__, DEFAULT_KEY, name) not in fields
    }
    for name in sorted(refused):
        _say_a_field_was_refused(handler, state_cls, name)
    return {k: v for k, v in view.items() if k not in refused}


async def _hydrate_state(
    state_cls: type[ServerState], form_data: dict[str, Any]
) -> Any:
    """Resolve ``state_cls`` through the registry and write back every
    declared field present in the submission.

    Each assignment goes through ``Field.__set__``, which coerces the form
    string to the field's declared type (``"12.5"`` → ``12.5``) and runs
    its validators — so the handler receives a typed, validated instance
    with no ``get()`` / ``setattr`` boilerplate. Fields absent from the
    submission keep their persisted / default value, so a partial form
    never wipes the rest of the state.

    Validation is **collected, not raised**: when a coercion or a
    validator rejects a value, the (already rolled-back) assignment leaves
    the field at its prior value and the message is stashed under
    ``instance._bz_errors[field]``, surfaced via the ``State.errors``
    property. The handler inspects ``form.errors`` and decides what to do
    (typically re-render the form zone so each ``form_field`` shows its
    message). Collecting — rather than stopping at the first bad field —
    lets the user see every error in one pass, the way real forms behave.

    ``await state_cls.load()`` and not ``state_cls()``: this path runs on
    the LOOP — the action route is a coroutine, and injection precedes
    the handler's offload — so the synchronous shortcut cannot hydrate
    there when the backend reads asynchronously. ``load()`` is exactly the
    door provided for it.
    """
    instance = await state_cls.load()
    write_submission(instance, {
        name: form_data[name]
        for name in state_cls._all_fields() if name in form_data
    })
    return instance


async def _inject_signature_args(
    handler: Callable[..., Any],
    request: Request,
    bound_args: list[Any],
    bound_kwargs: dict[str, Any],
    fields: frozenset[str] | None,
) -> tuple[list[Any], dict[str, Any]]:
    """Build the final ``(args, kwargs)`` tuple for ``handler``.

    Phase 1 wiring :

    - Bound args from a ``functools.partial`` are passed positionally.
    - Bound kwargs are passed as kwargs.
    - For every ``handler`` parameter that has a name match in the
      request's form data and isn't already in ``bound_kwargs``, the
      form value is forwarded.

    A parameter annotated with a ``ServerState`` subclass
    (``def save(form: CartForm)``) is resolved through the registry and
    **hydrated from the submission** : every declared field the request
    may write (:func:`_writable`) and the form data carries is written
    back (coerced + validated via ``Field.__set__``).
    Handlers can still call ``CartState()`` directly for state they don't
    want bound to the form, and ``state.form_value()`` stays the escape hatch for
    one-off unbound fields.
    """
    sig = _cached_signature(handler)
    state_params = _state_params(handler)
    payload_params = _payload_params(handler)
    # Form data lives on the active RenderContext — the render-context
    # middleware parses the body once at the top of the request and
    # stashes it there.
    ctx = current_context()
    form_data: dict[str, Any] = ctx.form_data or {}

    kwargs = dict(bound_kwargs)
    free = {param.name for param in _free_parameters(sig, len(bound_args))}
    named_params: set[str] = set()
    has_var_keyword = False
    for name, param in sig.parameters.items():
        if param.kind is inspect.Parameter.VAR_KEYWORD:
            has_var_keyword = True
            continue
        if param.kind is inspect.Parameter.VAR_POSITIONAL:
            continue
        named_params.add(name)
        if name in kwargs or name not in free:
            continue
        if name in state_params:
            state_cls = state_params[name]
            kwargs[name] = await _hydrate_state(
                state_cls, _writable(handler, state_cls, form_data, fields)
            )
            continue
        if name in payload_params:
            payload_cls = payload_params[name]
            raw = form_data.get(payload_cls.WIRE_FIELD)
            if raw is None:
                # Loud, because the alternative is a handler that runs with
                # a default-constructed payload and mutates the wrong row.
                raise BretzelError(
                    f"{getattr(handler, '__name__', handler)!r} declares "
                    f"{name}: {payload_cls.__name__}, but the submission "
                    f"carries no {payload_cls.WIRE_FIELD!r} field. The "
                    f"component that fires this action is not emitting its "
                    f"payload carrier."
                )
            kwargs[name] = payload_cls.from_wire(raw)
            continue
        # ``mode`` itself, else THE one ``<State>.mode`` sent — two raise
        # (``state/_wire_name.lookup``): picking one was a silent loss.
        annotation = _plain_hints(handler).get(name)
        found, raw = lookup(form_data, name, annotation)
        if found:
            if annotation is None:
                kwargs[name] = raw
                continue
            provided, value = coerce_form_value(raw, annotation)
            if provided:
                kwargs[name] = value
            elif param.default is inspect.Parameter.empty:
                kwargs[name] = None
        elif param.default is not inspect.Parameter.empty and form_data:
            _say_a_parameter_got_no_field(ctx, handler, name, form_data)

    # A handler declared with ``**kwargs`` wants to receive every form
    # field that wasn't already bound — typical for generic mutators
    # (``def server_changed(**kwargs): for k, v in kwargs.items(): …``).
    # Underscore-prefixed fields are wire plumbing (``_args``), never
    # handler input.
    if has_var_keyword:
        for name, value in form_data.items():
            if name in kwargs or name in named_params or name.startswith("_"):
                continue
            kwargs[name] = value

    if unfilled := _unfilled(sig, len(bound_args), kwargs):
        raise BretzelError(_say_unfilled(handler, unfilled, form_data))
    return list(bound_args), kwargs


def _free_parameters(sig: inspect.Signature, bound: int) -> Iterator[inspect.Parameter]:
    """The named parameters left once the ``bound`` positional values of a
    ``partial`` have filled theirs."""
    for param in sig.parameters.values():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        if bound and param.kind is not param.KEYWORD_ONLY:
            bound -= 1
            continue
        yield param


def message_parameter(handler: Callable[..., Any], bound: int) -> str | None:
    """The parameter that receives each message: the first positional one
    past the ``bound`` values a ``partial`` carries — ``None`` without one."""
    return next((param.name for param in _free_parameters(_cached_signature(handler), bound)
                 if param.kind is not param.KEYWORD_ONLY), None)


async def _deliver_messages(
    handler: Callable[..., Any],
    request: Request,
    bound_args: list[Any],
    bound_kwargs: dict[str, Any],
    fields: frozenset[str] | None,
    messages: list[Any],
) -> None:
    """Call ``handler`` once per message, in the order sent: the message
    as its first free positional argument, the rest injected once, as for
    any action. The caller redraws once, after the last."""
    name = message_parameter(handler, len(bound_args))
    if name is None:
        raise BretzelError(
            f"{getattr(handler, '__name__', handler)!r} receives messages but "
            f"takes no parameter for them: write `def handler(content): …`."
        )
    _args, kwargs = await _inject_signature_args(
        handler, request, bound_args, {**bound_kwargs, name: None}, fields
    )
    for content in messages:
        await call_without_blocking(handler, *bound_args, **{**kwargs, name: content})


def _unfilled(sig: inspect.Signature, bound: int, kwargs: dict[str, Any]) -> list[str]:
    """The required parameters nothing fills: past the ``bound`` positional
    values a ``partial`` carries, without a default, absent from ``kwargs``."""
    return [param.name for param in _free_parameters(sig, bound)
            if param.default is param.empty and param.name not in kwargs]


def _say_unfilled(handler: Callable[..., Any], missing: list[str],
                  form_data: dict[str, Any]) -> str:
    """Why the call would be a bare ``TypeError``, and the shapes that work.

    ``def set_tab(value: str)`` on ``ui.tabs(value=view.tab)`` answered 500
    with ``missing 1 required positional argument`` (Kairos):
    the tabs post ``View.tab``, and a parameter is filled BY NAME.
    """
    fn = getattr(handler, "__name__", repr(handler))
    sent = sorted(k for k in form_data if not k.startswith("_"))
    parsed = [(k, split_wire_name(k)) for k in sent]
    states = [parts[0] for _k, parts in parsed if parts]
    name = missing[0]
    shapes = [f"give the control `name={name!r}`"]
    if parsed:
        key, parts = parsed[0]
        shapes[0] = f"name it after a field sent — `def {fn}({parts[2] if parts else key}: str)`"
    if states:
        state = min(states)
        shapes.append(f"take the state — `def {fn}({state.lower()}: {state})`")
    shapes.append("bind it with `functools.partial`, or give it a default")
    return (
        f"{fn}({', '.join(missing)}): nothing fills {name!r}. A handler "
        f"parameter is filled BY NAME from the submission, and it sent "
        f"{', '.join(sent) or 'no field'}. To fix: {'; '.join(shapes)}."
    )


#: Annotations a form field can fill — the only parameters worth a warning.
_FIELD_SHAPED = (str, int, float, bool)


def _say_a_parameter_got_no_field(
    ctx: Any, handler: Callable[..., Any], name: str, form_data: dict[str, Any]
) -> None:
    """In dev, say once that a parameter ran on its default.

    ``def set_search(q: str = "")`` with no field named ``q`` in the
    submission runs with ``q=""``, answers 204, and nothing happens — the
    most common cause being ``value=str(state.q)``, whose cast drops the
    ``name=`` stamp. Dev only, once per (handler, parameter): production
    keeps its logs quiet.
    """
    app = getattr(ctx, "app", None)
    config = getattr(app, "config", None)
    if not getattr(config, "is_dev", False):
        return
    annotation = _plain_hints(handler).get(name)
    if annotation is not None and annotation not in _FIELD_SHAPED:
        return
    key = (getattr(handler, "__qualname__", repr(handler)), name)
    if not _first_time(app, key):
        return
    fields = ", ".join(sorted(k for k in form_data if not k.startswith("_"))) or "none"
    print(
        f"[bretzel] WARN: {key[0]}({name}): no field named {name!r} in the "
        f"submission (fields: {fields}) — the handler ran with its default.\n"
        f"[bretzel]       Name the input {name!r}, or pass the state field "
        f"itself to value= (a str() cast drops its name)."
    )


def _say_a_field_was_refused(
    handler: Callable[..., Any], state_cls: type, name: str
) -> None:
    """Log once that a state field arrived which the request may not
    write — and so was not written.

    Either a client added it to the body, or the app expects a field its
    page does not render where the request is sent from (a control
    outside the form, a zone inside one refreshed alone). Both deserve a
    line, in production too; neither may write the state.
    """
    key = (getattr(handler, "__qualname__", repr(handler)), state_cls.__qualname__, name)
    if _first_time(getattr(current_context(), "app", None), key):
        _log.warning(
            "%s(%s): field %r arrived, but no control of this request renders "
            "it — not written. Render its control inside the form, or take "
            "it as a parameter of the handler.",
            *key,
        )


def _first_time(app: Any, key: tuple[str, ...]) -> bool:
    """``True`` the first time this process says ``key``: a warning about
    the code of a handler would otherwise repeat on every request."""
    said = getattr(app, "_bz_said", None)
    if said is None:
        said = set()
        if app is not None:
            app._bz_said = said
    if key in said:
        return False
    said.add(key)
    return True


def _push_addressable_url(request: Any, ctx: Any) -> None:
    """Recompose the address from the addressable states, and push it.

    The PATH comes from ``HX-Current-URL``: an action POSTs to
    ``/_bretzel/action/<id>``, so its own URL says nothing about the page
    being looked at. Without that header (a client that is not htmx), we
    push nothing rather than guess — a wrong address is worse than an
    absent one.

    The UNDECLARED parameters of the current URL are preserved: an app
    can carry its own (``?utm_source=…``, a campaign id), and
    overwriting them on the first sort would be a silent regression.
    """
    registry = ctx.state_registry
    if registry is None or not registry.addressable_changed(ctx.changed_fields):
        return
    current = request.headers.get("HX-Current-URL")
    if not current:
        return

    split = urlsplit(current)
    params = dict(parse_qsl(split.query, keep_blank_values=True))
    # The DECLARED parameters are recomposed IN FULL, not merged. A
    # field back at its default leaves ``addressable_params()``; merging
    # it would therefore leave the old value in place — and since the URL
    # is authoritative on the next action, it would re-seed what the user
    # has just left.
    #
    # What the app carried itself (``?utm_source=``, a campaign id) is
    # not declared, so it survives.
    for stale in registry.addressable_param_names():
        params.pop(stale, None)
    params.update(registry.addressable_params())
    ctx.set_header(
        "HX-Push-Url",
        urlunsplit(("", "", split.path, urlencode(params), split.fragment)),
    )
