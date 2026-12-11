from app.analyzers.parsers.tree_sitter_adapter import TreeSitterAdapter


class JavaParser(TreeSitterAdapter):
    language = "java"
    extensions = (".java",)

    def __init__(self):
        super().__init__("java")


class CParser(TreeSitterAdapter):
    language = "c"
    extensions = (".c", ".h")

    def __init__(self):
        super().__init__("c")


class CppParser(TreeSitterAdapter):
    language = "cpp"
    extensions = (".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx")

    def __init__(self):
        super().__init__("cpp")


class GoParser(TreeSitterAdapter):
    language = "go"
    extensions = (".go",)

    def __init__(self):
        super().__init__("go")


class RustParser(TreeSitterAdapter):
    language = "rust"
    extensions = (".rs",)

    def __init__(self):
        super().__init__("rust")


class CSharpParser(TreeSitterAdapter):
    language = "csharp"
    extensions = (".cs",)

    def __init__(self):
        super().__init__("csharp")
