from pathlib import Path

from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.codebase import EntityType, RelationshipType
from app.analyzers.parsers.javascript_parser import JavaScriptParser
from app.analyzers.parsers.html_parser import HTMLParser


def test_angular_component_and_service_metadata(tmp_path):
    source = tmp_path / "app.component.ts"
    source.write_text("""
import { Component, Injectable } from '@angular/core';
@Component({ selector: 'app-card', templateUrl: './card.html' })
export class CardComponent {
  constructor(private api: CardService) {}
}
@Injectable({ providedIn: 'root' })
export class CardService {}
""")
    parsed = JavaScriptParser().parse_file(source, "app.component.ts")
    assert [c.name for c in parsed.angular_components] == ["CardComponent"]
    assert parsed.angular_components[0].selector == "app-card"
    assert parsed.angular_components[0].template_url == "./card.html"
    assert [s.name for s in parsed.angular_services] == ["CardService"]
    assert parsed.angular_injections[0].dependency == "CardService"


def test_angular_template_binding_kinds(tmp_path):
    source = tmp_path / "card.html"
    source.write_text("""
<app-card [title]="heading" (click)="save()" [(value)]="model"
          *ngIf="visible">{{ heading }}</app-card>
""")
    parsed = HTMLParser().parse_file(source, "card.html")
    kinds = {b.kind for b in parsed.angular_bindings}
    assert {"property", "event", "two_way", "structural"} <= kinds


def test_angular_entities_and_template_selector_relationship(tmp_path):
    (tmp_path / "card.component.ts").write_text("""
import { Component } from '@angular/core';
@Component({ selector: 'app-card', templateUrl: './card.html' })
export class CardComponent {}
""")
    (tmp_path / "card.html").write_text(
        '<app-card [title]="heading" (save)="submit()"></app-card>'
    )
    model = CodebaseBuilder().build(
        tmp_path, ["card.component.ts", "card.html"]
    )
    assert any(e.type == EntityType.ANGULAR_COMPONENT for e in model.entities.values())
    assert any(e.type == EntityType.ANGULAR_BINDING for e in model.entities.values())
    assert any(r.type == RelationshipType.RENDERS for r in model.relationships)
    assert any(r.type == RelationshipType.USES_TEMPLATE for r in model.relationships)
    assert any(r.type == RelationshipType.INJECTS for r in model.relationships) is False
