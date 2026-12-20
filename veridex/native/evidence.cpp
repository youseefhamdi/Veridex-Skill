// Batched reciprocal rank fusion or mapping PDF cell boxes to grid spans.
#include <iostream>
#include <map>
#include <sstream>
#include <vector>
#include <iomanip>
#include <algorithm>
#include <cmath>
int main() {
    std::cout << std::setprecision(17);
    std::string line;
    while (std::getline(std::cin,line)) {
        std::istringstream in(line);
        char mode;
        if (!(in >> mode)) return 2;
        if (mode=='R') {
            std::map<int,double> scores;
            int id, rank;
            while (in >> id) {
                if (!(in >> rank) || id<1 || rank<0) return 2;
                scores[id] += 1.0/(30+rank);
            }
            for (auto [id,s] : scores) std::cout << id << ':' << s << ' ';
        } else if (mode=='G') {
            int n,m;
            if (!(in>>n>>m) || n<2 || m<2 || n>100000 || m>100000) return 2;
            std::vector<double> x(n),y(m);
            for (auto grid : {&x,&y}) {
                for (double &v : *grid) if (!(in>>v)) return 2;
                if (!std::is_sorted(grid->begin(),grid->end())) return 2;
            }
            double a,b,c,d;
            auto pos=[](const auto& g,double v){return std::lower_bound(g.begin(),g.end(),v)-g.begin();};
            while (in>>a) {
                if (!(in>>b>>c>>d)) return 2;
                std::cout << pos(x,a) << ' ' << pos(y,b) << ' ' << pos(x,c) << ' ' << pos(y,d) << ' ';
            }
        } else return 2;
        std::cout << '\n';
    }
}
