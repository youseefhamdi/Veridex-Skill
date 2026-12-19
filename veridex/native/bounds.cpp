// stdin: one conjunction per line. Each token is an operator and a decimal.
// Only the caller's validated numeric tokens reach Z3.
#include <z3++.h>
#include <iostream>
#include <sstream>
#include <regex>
int main() {
    const std::regex number("-?[0-9]{1,15}(\\.[0-9]{1,12})?");
    std::string row;
    z3::context ctx;
    auto x = ctx.real_const("x");
    while (std::getline(std::cin,row)) {
        std::istringstream input(row);
        std::string op, value;
        z3::solver solver(ctx);
        solver.set("timeout",1000u);
        int count = 0;
        while (input >> op) {
            if (!(input >> value) || !std::regex_match(value,number) || ++count>32) return 2;
            auto y = ctx.real_val(value.c_str());
            if (op=="<") solver.add(x<y);
            else if (op==">") solver.add(x>y);
            else if (op=="<=") solver.add(x<=y);
            else if (op==">=") solver.add(x>=y);
            else if (op=="=") solver.add(x==y);
            else return 2;
        }
        if (count<2) return 2;
        std::cout << solver.check() << '\n';
    }
}
