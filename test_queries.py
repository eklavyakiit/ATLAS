from src.app.graph.connection import get_driver

from src.app.graph.queries import (
    get_functions,
    get_dependencies,
    get_dependents,
    get_call_chain
)


repo_url = "https://github.com/eklavyakiit/mini_commerce.git"


with get_driver() as driver:

    functions = get_functions(driver, repo_url)

    print("\nAvailable Functions:")

    for i, function in enumerate(functions):
        print(i, function["name"])

    if functions:

        index = int(input("\nSelect function index: "))

        selected = functions[index]

        entity_id = selected["id"]

        print("\nSelected:", selected["name"])

        print("\nDependencies:")
        for item in get_dependencies(driver, entity_id):
            print(item)

        print("\nDependents:")
        for item in get_dependents(driver, entity_id):
            print(item)

        print("\nCall Chains:")
        for item in get_call_chain(driver, entity_id):
            print(item)