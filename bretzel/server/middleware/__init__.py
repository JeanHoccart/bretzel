"""Framework middlewares wrapping the underlying FastAPI.

Inbound order (outermost → innermost):

- :class:`CompressionMiddleware <.compression.CompressionMiddleware>` —
  gzip on the way back, outside everything else; a request for a stream
  (``Accept: text/event-stream``) goes straight through, with no
  compressor kept alive as long as the page.
- :class:`ScreenHintMiddleware <.screen_hint.ScreenHintMiddleware>` — a
  phone's first page, before any ``bz_screen`` cookie, drawn for a phone
  from the ``Sec-CH-UA-Mobile`` client hint.
0. :class:`SecurityHeadersMiddleware <.security.SecurityHeadersMiddleware>`
   — sets the security headers on the response on the way back. The
   outermost of the five so as to cover what the layers below produce on
   their own (a CSRF 403, an auth 401).
1. :class:`SessionMiddleware <.session.SessionMiddleware>` — mints /
   reads the ``Bretzel_session`` cookie; stashes ``session_id`` and
   parsed cookies on ``request.state``.
2. :class:`CSRFMiddleware <.csrf.CSRFMiddleware>` — verifies the
   per-session ``X-Bretzel-CSRF`` header on non-safe HTTP methods.
   Skipped for ``/_bretzel/action/*`` (those carry their own HMAC).
3. :class:`AuthMiddleware <.auth.AuthMiddleware>` — verifies the
   ``Bretzel_auth`` cookie and pins ``request.state.user``.
4. :class:`RenderContextMiddleware <.render_context.RenderContextMiddleware>`
   — composes the :class:`~bretzel.render.context.RenderContext` that
   the rest of the pipeline reads from; buffers + parses the form
   body once and splits the V3 namespaced client-state fields
   (``Class.key.field``) from regular handler args.
"""
