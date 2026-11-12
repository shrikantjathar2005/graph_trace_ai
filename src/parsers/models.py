"""
Domain models for AST-extracted software entities and provenance.

This module defines the immutable value objects for classes, functions,
methods, imports, and syntactic call sites produced by Tree-sitter language parsers.

Note on Terminology:
    Tree-sitter produces a Concrete Syntax Tree (CST) representing all syntactic tokens,
    delimiters, and punctuations. This parser layer traverses the CST and filters it into
    an Abstract Syntax Tree (AST) domain representation suitable for Knowledge Graph construction.
"""

from typing import Any, Dict, Optional, Tuple, Union
from pydantic import BaseModel, ConfigDict, Field


class AnnotationLiteralValue(BaseModel):
    """
    Primitive, enum, class literal, or string literal annotation argument.
    """
    model_config = ConfigDict(frozen=True)

    kind: str = Field(..., description="'string', 'int', 'float', 'boolean', 'enum', or 'class_literal'")
    value: Union[str, int, float, bool] = Field(..., description="Normalized representation of literal.")
    raw_text: str = Field(..., description="Verbatim source code of literal value.")


class AnnotationArrayValue(BaseModel):
    """
    Array or list of annotation values (e.g. {'/api/v1', '/api/v2'}).
    """
    model_config = ConfigDict(frozen=True)

    elements: Tuple[Union[AnnotationLiteralValue, "ExtractedAnnotation", "AnnotationArrayValue"], ...] = Field(
        default_factory=tuple,
        description="Elements contained within annotation array initializer."
    )


class ExtractedAnnotation(BaseModel):
    """
    Structured, fully immutable representation of a source code annotation.

    What:
        Captures annotation name, source coordinates, raw text, and parsed positional/named arguments.
    Why:
        Preserves declarative framework metadata (Spring, JAX-RS, etc.) as exact syntax evidence
        without prematurely performing semantic framework resolution.
    """
    model_config = ConfigDict(frozen=True)

    name: str = Field(..., description="Simple annotation name as written in source (e.g. 'GetMapping').")
    qualified_name: Optional[str] = Field(None, description="Resolved FQCN if determinable, or None if unresolved.")
    resolution_status: str = Field(default="unresolved", description="'resolved', 'unresolved', or 'ambiguous'")
    positional_arguments: Tuple[Union[AnnotationLiteralValue, AnnotationArrayValue, "ExtractedAnnotation"], ...] = Field(
        default_factory=tuple,
        description="Positional arguments passed to annotation."
    )
    named_arguments: Tuple[Tuple[str, Union[AnnotationLiteralValue, AnnotationArrayValue, "ExtractedAnnotation"]], ...] = Field(
        default_factory=tuple,
        description="Immutable sequence of (key, value) pairs representing named arguments."
    )
    raw_text: str = Field(..., description="Verbatim source code of the annotation declaration.")
    start_line: int = Field(..., ge=1, description="1-based starting line number.")
    end_line: int = Field(..., ge=1, description="1-based ending line number.")
    start_column: int = Field(default=0, ge=0, description="0-based starting column index.")
    end_column: int = Field(default=0, ge=0, description="0-based ending column index.")


class ExtractedField(BaseModel):
    """
    Structured metadata representing an explicitly declared class or interface field.

    What:
        Captures field name, declared type, modifiers, annotations, initializer text, and coordinates.
    Why:
        Kept as structured class metadata in M4.1 rather than separate graph nodes,
        preventing graph bloat while preserving injection and state evidence.
    """
    model_config = ConfigDict(frozen=True)

    name: str = Field(..., description="Field identifier name.")
    type_annotation: Optional[str] = Field(None, description="Declared type of the field.")
    modifiers: Tuple[str, ...] = Field(default_factory=tuple, description="Modifiers (e.g. 'private', 'static', 'final').")
    annotations: Tuple[ExtractedAnnotation, ...] = Field(default_factory=tuple, description="Annotations on field.")
    initializer_text: Optional[str] = Field(None, description="Source text of field initializer if present.")
    start_line: int = Field(..., ge=1, description="1-based starting line.")
    end_line: int = Field(..., ge=1, description="1-based ending line.")
    start_column: int = Field(default=0, ge=0, description="0-based starting column index.")
    end_column: int = Field(default=0, ge=0, description="0-based ending column index.")


class ExtractedRecordComponent(BaseModel):
    """
    Structured metadata representing a component in a Java 14+ Record header.

    What:
        Captures component name, type, annotations, and source coordinates.
    Why:
        Distinguishes record components from explicitly declared fields and methods
        without inventing synthetic coordinates for compiler-generated accessors.
    """
    model_config = ConfigDict(frozen=True)

    name: str = Field(..., description="Record component identifier.")
    type_annotation: str = Field(..., description="Declared type of record component.")
    annotations: Tuple[ExtractedAnnotation, ...] = Field(default_factory=tuple, description="Annotations on component.")
    start_line: int = Field(..., ge=1, description="1-based starting line.")
    end_line: int = Field(..., ge=1, description="1-based ending line.")
    start_column: int = Field(default=0, ge=0, description="0-based starting column index.")
    end_column: int = Field(default=0, ge=0, description="0-based ending column index.")


class DeclaredParameter(BaseModel):
    """
    Represents an explicitly declared parameter in a method, constructor, or function signature.
    """
    model_config = ConfigDict(frozen=True)

    name: str = Field(..., description="Parameter identifier name.")
    type_annotation: Optional[str] = Field(None, description="Declared source type string.")
    canonical_type: Optional[str] = Field(None, description="Erased canonical type representation.")
    is_varargs: bool = Field(default=False, description="True if parameter is variable arity (e.g. T...).")
    generic_bound: Optional[str] = Field(None, description="Leftmost generic bound if parameter is a type variable.")
    modifiers: Tuple[str, ...] = Field(default_factory=tuple, description="Parameter modifiers (e.g. 'final').")
    annotations: Tuple[ExtractedAnnotation, ...] = Field(default_factory=tuple, description="Annotations on parameter.")


class ExtractedClass(BaseModel):
    """
    Represents an object-oriented class, interface, enum, or record extracted from source code.

    What:
        Contains class name, hierarchy, decorators, docstring, coordinates,
        snapshot-specific entity ID, and stable cross-snapshot symbol key.
    Why:
        Forms the basis for :Class nodes in the Software Knowledge Graph.
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str = Field(..., description="Snapshot-specific unique identifier (class:<snap>:<file>:<qualname>).")
    symbol_key: str = Field(..., description="Stable cross-snapshot logical symbol key (class:<file>:<qualname>).")
    name: str = Field(..., description="Class name as defined in source.")
    qualified_name: str = Field(..., description="Full scope path within module (e.g. OuterClass.InnerClass).")
    parent_classes: Tuple[str, ...] = Field(default_factory=tuple, description="Names of explicitly inherited base classes.")
    decorators: Tuple[str, ...] = Field(default_factory=tuple, description="Decorator expressions applied to the class.")
    docstring: Optional[str] = Field(None, description="Class documentation string if present.")
    start_line: int = Field(..., ge=1, description="1-based starting line number in source.")
    end_line: int = Field(..., ge=1, description="1-based ending line number in source.")

    # Multi-language & Java extensions (defaulting gracefully for Python backward-compatibility)
    declaration_kind: str = Field(default="class", description="Declaration classification: 'class', 'interface', 'enum', or 'record'.")
    modifiers: Tuple[str, ...] = Field(default_factory=tuple, description="Modifiers (e.g. 'public', 'abstract', 'final', 'sealed').")
    type_parameters: Tuple[str, ...] = Field(default_factory=tuple, description="Generic type parameter declarations (e.g. '<T extends Number>').")
    implemented_interfaces: Tuple[str, ...] = Field(default_factory=tuple, description="Explicitly implemented interfaces.")
    annotations: Tuple[ExtractedAnnotation, ...] = Field(default_factory=tuple, description="Structured annotations applied.")
    fields: Tuple[ExtractedField, ...] = Field(default_factory=tuple, description="Explicitly declared fields.")
    record_components: Tuple[ExtractedRecordComponent, ...] = Field(default_factory=tuple, description="Components if record declaration.")


class ExtractedFunction(BaseModel):
    """
    Represents a standalone or nested function.

    What:
        Stores function signature, parameters, return annotation, decorators, line span,
        snapshot-specific entity ID, and stable cross-snapshot symbol key.
    Why:
        Forms the basis for :Function nodes in the Software Knowledge Graph.
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str = Field(..., description="Snapshot-specific unique identifier (func:<snap>:<file>:<qualname>).")
    symbol_key: str = Field(..., description="Stable cross-snapshot logical symbol key (func:<file>:<qualname>).")
    name: str = Field(..., description="Function identifier name.")
    qualified_name: str = Field(..., description="Scope path (e.g. top_func, outer_func.<locals>.inner_func, or Method.<locals>.helper).")
    parameters: Tuple[str, ...] = Field(default_factory=tuple, description="Function parameter names and annotations.")
    return_annotation: Optional[str] = Field(None, description="Explicit return type hint string.")
    decorators: Tuple[str, ...] = Field(default_factory=tuple, description="Decorator expressions applied.")
    docstring: Optional[str] = Field(None, description="Function documentation string if present.")
    start_line: int = Field(..., ge=1, description="1-based starting line in source.")
    end_line: int = Field(..., ge=1, description="1-based ending line in source.")
    is_async: bool = Field(default=False, description="True if defined with async def.")
    is_nested: bool = Field(default=False, description="True if defined inside another function or method.")


class ExtractedMethod(BaseModel):
    """
    Represents a function directly bound to a class scope (class method).

    What:
        Stores method association with class, parameters, type (instance/static/class/property),
        line coordinates, snapshot-specific entity ID, and stable cross-snapshot symbol key.
    Why:
        Enables the graph to distinguish free functions from class methods and link CONTAINS_METHOD edges.
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str = Field(..., description="Snapshot-specific unique identifier (method:<snap>:<file>:<class>:<name>).")
    symbol_key: str = Field(..., description="Stable cross-snapshot logical symbol key (method:<file>:<class>:<name>).")
    class_name: str = Field(..., description="Name of the enclosing class.")
    class_qualified_name: str = Field(..., description="Qualified scope of the enclosing class.")
    name: str = Field(..., description="Method identifier name.")
    qualified_name: str = Field(..., description="Full qualified name (e.g. MyClass.my_method).")
    parameters: Tuple[str, ...] = Field(default_factory=tuple, description="Method parameter names and annotations.")
    return_annotation: Optional[str] = Field(None, description="Explicit return type hint string.")
    decorators: Tuple[str, ...] = Field(default_factory=tuple, description="Decorator expressions applied.")
    docstring: Optional[str] = Field(None, description="Method documentation string if present.")
    start_line: int = Field(..., ge=1, description="1-based starting line in source.")
    end_line: int = Field(..., ge=1, description="1-based ending line in source.")
    is_async: bool = Field(default=False, description="True if defined with async def.")
    method_type: str = Field(default="instance", description="Method classification: instance, classmethod, staticmethod, or property.")

    # Multi-language & Java extensions
    is_constructor: bool = Field(default=False, description="True if constructor declaration.")
    canonical_parameters: Tuple[str, ...] = Field(default_factory=tuple, description="Canonical erased parameter type strings.")
    declared_parameters: Tuple[DeclaredParameter, ...] = Field(default_factory=tuple, description="Rich declared parameter models.")
    type_parameters: Tuple[str, ...] = Field(default_factory=tuple, description="Generic type parameter declarations.")
    modifiers: Tuple[str, ...] = Field(default_factory=tuple, description="Modifiers (e.g. 'public', 'static', 'abstract', 'final').")
    annotations: Tuple[ExtractedAnnotation, ...] = Field(default_factory=tuple, description="Structured annotations applied.")
    throws_declarations: Tuple[str, ...] = Field(default_factory=tuple, description="Checked exceptions in throws clause.")
    is_synthetic: bool = Field(default=False, description="True if compiler-generated without distinct source declaration.")


class ExtractedImport(BaseModel):
    """
    Represents an import statement or individual imported symbol.

    What:
        Records imported module, symbol, alias, and coordinates.
    Why:
        Forms the basis for deterministic :IMPORTS edges in the Knowledge Graph.
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str = Field(..., description="Deterministic unique identifier.")
    imported_module: str = Field(..., description="Module path (e.g. os, pathlib, or relative .core).")
    imported_symbol: Optional[str] = Field(None, description="Specific symbol imported (e.g. Path), or None for full module import.")
    alias: Optional[str] = Field(None, description="Local alias assigned via 'as <alias>'.")
    is_from_import: bool = Field(default=False, description="True if 'from x import y' statement.")
    start_line: int = Field(..., ge=1, description="1-based starting line.")
    end_line: int = Field(..., ge=1, description="1-based ending line.")
    start_column: int = Field(default=0, ge=0, description="0-based starting column index.")
    end_column: int = Field(default=0, ge=0, description="0-based ending column index.")

    # Multi-language & Java extensions
    is_static: bool = Field(default=False, description="True if 'import static' statement.")
    is_wildcard: bool = Field(default=False, description="True if wildcard import (e.g. 'import java.util.*').")


class ExtractedCallSite(BaseModel):
    """
    Represents a syntactic invocation or call expression found in source code.

    What:
        Captures caller scope, called expression, call type, and tentative resolution status.
    Why:
        Supplies deterministic evidence for potential :CALLS edges without prematurely guessing targets.
    """
    model_config = ConfigDict(frozen=True)

    entity_id: str = Field(..., description="Deterministic unique identifier.")
    caller_qualified_name: Optional[str] = Field(None, description="Enclosing function/method qualified name, or None if module-level.")
    called_expression: str = Field(..., description="Raw text of the called expression (e.g. self.helper, add, MyClass).")
    call_type: str = Field(default="direct", description="Call classification: direct, attribute, constructor, nested, or unknown.")
    source_file: str = Field(..., description="Relative file path where the call occurs.")
    start_line: int = Field(..., ge=1, description="1-based starting line.")
    end_line: int = Field(..., ge=1, description="1-based ending line.")
    start_column: int = Field(default=0, ge=0, description="0-based starting column index.")
    end_column: int = Field(default=0, ge=0, description="0-based ending column index.")
    resolution_status: str = Field(default="unresolved", description="Resolution confidence: 'unresolved' or 'resolved_local'.")
    resolved_target: Optional[str] = Field(None, description="Resolved entity ID if confidently matching a local symbol in scope.")

    # Multi-language & Java extensions
    method_name: Optional[str] = Field(None, description="Name of the invoked method or constructor.")
    receiver_expression: Optional[str] = Field(None, description="Syntactic receiver expression (e.g. 'this.service', 'Math').")
    argument_count: int = Field(default=0, ge=0, description="Number of arguments supplied at call site.")


class ParsingError(BaseModel):
    """
    Records an error or non-fatal anomaly encountered during parsing of a file.

    Why:
        Fulfills rule requiring that parsing failures are explainable and never silently ignored.
    """
    model_config = ConfigDict(frozen=True)

    relative_path: str = Field(..., description="File path where error occurred.")
    error_type: str = Field(..., description="Category: syntax_error, encoding_error, io_error, unsupported_syntax.")
    message: str = Field(..., description="Detailed description of the failure.")
    line_number: Optional[int] = Field(None, description="Line number if known.")


class ParsedFileResult(BaseModel):
    """
    Structured extraction result for an individual source code file.

    What:
        Aggregates classes, functions, methods, imports, call sites, and errors.
    Why:
        Standard output contract returned by any language-specific AST parser.
    """
    model_config = ConfigDict(frozen=True)

    relative_path: str = Field(..., description="Relative POSIX path of the file.")
    language: str = Field(..., description="Identified language (e.g. 'python').")
    size_bytes: int = Field(..., ge=0, description="Size of file on disk in bytes.")
    sha256_hash: str = Field(..., description="Cryptographic SHA-256 digest of file content.")
    classes: Tuple[ExtractedClass, ...] = Field(default_factory=tuple, description="Extracted classes.")
    functions: Tuple[ExtractedFunction, ...] = Field(default_factory=tuple, description="Module-level and nested functions.")
    methods: Tuple[ExtractedMethod, ...] = Field(default_factory=tuple, description="Class methods.")
    imports: Tuple[ExtractedImport, ...] = Field(default_factory=tuple, description="Import statements.")
    call_sites: Tuple[ExtractedCallSite, ...] = Field(default_factory=tuple, description="Syntactic call sites.")
    errors: Tuple[ParsingError, ...] = Field(default_factory=tuple, description="Non-fatal parsing errors.")


class RepositoryExtractionResult(BaseModel):
    """
    Aggregated extraction results across an entire repository snapshot.

    What:
        Contains full file extraction results, summary metrics, and error logs.
    Why:
        Clean input payload passed to Member 2 (Knowledge Graph Engine) for Neo4j persistence.
    """
    model_config = ConfigDict(frozen=True)

    snapshot_id: str = Field(..., description="Unique snapshot identifier.")
    repository_name: str = Field(..., description="Human-readable name of the repository.")
    total_files_parsed: int = Field(..., ge=0, description="Count of successfully parsed files.")
    total_classes: int = Field(..., ge=0, description="Total classes extracted.")
    total_functions: int = Field(..., ge=0, description="Total functions extracted.")
    total_methods: int = Field(..., ge=0, description="Total methods extracted.")
    total_imports: int = Field(..., ge=0, description="Total imports extracted.")
    total_calls: int = Field(..., ge=0, description="Total syntactic call sites extracted.")
    files: Tuple[ParsedFileResult, ...] = Field(default_factory=tuple, description="Detailed results per file.")
    parsing_errors: Tuple[ParsingError, ...] = Field(default_factory=tuple, description="All parsing errors encountered.")
