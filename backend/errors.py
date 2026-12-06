from flask import jsonify, render_template, request


class AppError(Exception):
    """Domain/service error carrying an HTTP status code and user-safe message."""

    def __init__(self, message: str, status_code: int = 400, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def is_api_request() -> bool:
    """Return True when the current request expects a JSON API response."""
    return (
        request.path.startswith('/api/')
        or request.path == '/summary'
        or request.is_json
        or 'application/json' in request.headers.get('Accept', '')
    )


def register_error_handlers(app):
    """Register centralized error handlers across JSON APIs and HTML pages."""

    @app.errorhandler(AppError)
    def handle_app_error(err: AppError):
        payload = {'error': err.message}
        if err.details:
            payload['details'] = err.details
        if is_api_request():
            return jsonify(payload), err.status_code
        return render_template(
            'error.html',
            status_code=err.status_code,
            title='Request Error',
            message=err.message,
        ), err.status_code

    @app.errorhandler(400)
    def handle_bad_request(err):
        if is_api_request():
            return jsonify({'error': 'Bad request'}), 400
        return render_template('error.html', status_code=400, title='Bad Request', message='Invalid request.'), 400

    @app.errorhandler(401)
    def handle_unauthorized(err):
        if is_api_request():
            return jsonify({'error': 'Authentication required'}), 401
        return render_template('error.html', status_code=401, title='Unauthorized', message='Please sign in to continue.'), 401

    @app.errorhandler(403)
    def handle_forbidden(err):
        if is_api_request():
            return jsonify({'error': 'Administrator access required'}), 403
        return render_template(
            'error.html',
            status_code=403,
            title='Access Denied',
            message='You do not have permission to view this page.',
        ), 403

    @app.errorhandler(404)
    def handle_not_found(err):
        if is_api_request():
            return jsonify({'error': 'Resource not found'}), 404
        return render_template(
            'error.html',
            status_code=404,
            title='Page Not Found',
            message='The requested page or resource could not be found.',
        ), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(err):
        if is_api_request():
            return jsonify({'error': 'Method not allowed'}), 405
        return render_template(
            'error.html',
            status_code=405,
            title='Method Not Allowed',
            message='This HTTP method is not supported for the requested endpoint.',
        ), 405

    @app.errorhandler(413)
    def handle_payload_too_large(err):
        if is_api_request():
            return jsonify({'error': 'Request payload too large'}), 413
        return render_template(
            'error.html',
            status_code=413,
            title='Payload Too Large',
            message='The submitted data exceeds the allowed size limit.',
        ), 413

    @app.errorhandler(500)
    def handle_internal_error(err):
        app.logger.exception('Unhandled server error: %s', err)
        if is_api_request():
            return jsonify({'error': 'An internal server error occurred'}), 500
        return render_template(
            'error.html',
            status_code=500,
            title='Server Error',
            message='Something went wrong on our end. Please try again shortly.',
        ), 500
