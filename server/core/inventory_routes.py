"""POST /api/inventory-cards: one inventory piece and its photos in, its draft Character Forge card out.

register(app) adds the route to a Flask app. The route validates the form, calls inventory_cards.make_card (which writes nothing
on bad input), then stores each photo with linked_images.add under role other, tag 'inventory photo' and a private note.
A photo whose sha256 is already stored for that card is skipped. A photo that is refused is listed in photo_errors in the same
answer; the other photos in the request are still stored. Nothing here logs file bytes or hashes.
"""
import hashlib
import os

from flask import jsonify, request

from . import inventory_cards, linked_images

MAX_PHOTOS = 3
PHOTO_ROLE = "other"
PHOTO_TAG = "inventory photo"
PHOTO_NOTE = "Private reference, never public"


def _stored_digests(slug):
    """sha256 values already recorded as provenance for the linked images of this card."""
    found = set()
    for _, rec in linked_images._scan(linked_images._dir(slug)):
        prov = rec.get("provenance")
        if isinstance(prov, dict) and prov.get("sha256"):
            found.add(prov["sha256"])
    return found


def register(app):
    @app.route("/api/inventory-cards", methods=["POST"])
    def inventory_card():
        code = request.form.get("code", "")
        name = request.form.get("name", "")
        mini_count = request.form.get("mini_count", "")
        files = request.files.getlist("photos")
        if len(files) > MAX_PHOTOS:
            return jsonify({"error": "at most %d photos per piece" % MAX_PHOTOS}), 400
        if mini_count.strip():
            try:
                int(mini_count)
            except ValueError:
                return jsonify({"error": "mini_count must be a whole number"}), 400

        piece = {"code": code, "name": name, "mini_count": mini_count}
        try:
            card = inventory_cards.make_card(piece)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

        slug = card["slug"]
        seen = _stored_digests(slug)
        added = 0
        photo_errors = []
        for f in files:
            label = f.filename or ""
            data = f.read()
            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                continue
            ext = os.path.splitext(label)[1].lower()
            try:
                linked_images.add(slug, data, ext, PHOTO_ROLE, tag=PHOTO_TAG, note=PHOTO_NOTE,
                                  provenance={"sha256": digest})
            except (linked_images.ValidationError, linked_images.NotFound, linked_images.ReadOnlyEntry) as e:
                photo_errors.append({"file": label, "reason": str(e)})
                continue
            seen.add(digest)
            added += 1

        return jsonify({"slug": slug, "created": card["created"], "photos_added": added,
                        "photo_errors": photo_errors}), 201
