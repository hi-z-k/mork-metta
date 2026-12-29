!(let $m (py-call (importlib.import_module "math")) (py-call (getattr $m "sqrt") 16))
